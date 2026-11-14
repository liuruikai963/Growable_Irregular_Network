"""独立验证：阶段三输入三端口 HFSS 与既有输出 S3P 回接 ADS/HB。"""
import hashlib
import json
import re
import subprocess
import sys
import time
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'core'))
import config
from core.board_geometry import network_layout, apply_board_fillets
from core.network_contract import graph_from_netlist, port_net, junctions
from core.ads_hb_simulator import ADSHBSimulator
from core.version_manager import atomic_write_json
from pipeline_stage4_em_filleted import (write_hfss_script, validate_touchstone,
    validate_convergence, check_hfss_messages, board_hb_netlist)

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def input_microstrip(text):
    """仅将三端口移动到隔直及稳定 RC 的微带侧；外置器件留给 ADS。"""
    graph = graph_from_netlist(text, 'in')
    source, gate = port_net(graph, 'source'), port_net(graph, 'gate')
    def inner(terminal, kind):
        matches = [graph.comp_to_nets[c] for c in graph.net_to_comps[terminal]
                   if graph.components[c].comp_type == kind and '0' not in graph.comp_to_nets[c]]
        nodes = {next(n for n in ns if n != terminal) for ns in matches}
        if len(nodes) != 1:
            raise ValueError(f'{terminal}: 无法唯一确定{kind}另一端')
        return nodes.pop()
    src, dst = inner(source, 'C'), inner(gate, 'R')
    capacitors = [graph.comp_to_nets[c] for c in graph.net_to_comps[gate]
                  if graph.components[c].comp_type == 'C']
    if not any(set(ns) == {gate, dst} for ns in capacitors):
        raise ValueError('栅极稳定 RC 并联关系不匹配')
    lines = []
    for line in text.splitlines():
        if re.match(r'^\s*[CR]:', line):
            continue
        if re.match(r'^\s*Port:', line):
            fields = line.split()
            num = int(re.search(r'Num=(\d+)', line)[1])
            if num in (1, 2):
                fields[1] = src if num == 1 else dst
                line = ' '.join(fields)
        lines.append(line)
    return '\n'.join(lines) + '\n', src, dst


def main(reuse_input=None):
    stage3 = ROOT / 'results/03_joint_evaluation'
    old = ROOT / 'results/04_em_filleted_validation/em_filleted_summary.json'
    ip, op = stage3 / 'best_joint_input_circuit.net', stage3 / 'best_joint_output_circuit.net'
    previous = json.loads(old.read_text(encoding='utf8'))
    output_s3p = Path(previous['sparameter_file'])
    if previous['input_sha256'] != digest(ip) or previous['output_sha256'] != digest(op):
        raise ValueError('阶段三网表与已有输出 S3P 来源不一致，停止回接')
    if digest(output_s3p) != previous['sparameter_sha256']:
        raise ValueError('已有输出 S3P 哈希不一致')
    validate_touchstone(output_s3p, 3)
    folder = ROOT / 'results/input_output_em_test' / time.strftime('%Y%m%d_%H%M%S')
    folder.mkdir(parents=True, exist_ok=False)
    report = dict(state='RUNNING', input_netlist=str(ip), output_netlist=str(op),
                  output_s3p=str(output_s3p), input_sha256=digest(ip), output_sha256=digest(op))
    atomic_write_json(str(folder/'summary.json'), report)
    try:
        trimmed, src, dst = input_microstrip(ip.read_text(encoding='utf8'))
        (folder/'input_microstrip_boundary.net').write_text(trimmed, encoding='utf8')
        net = network_layout(trimmed, 'in')
        if len(net['ports']) != 3 or len(net['polygons']) != 1:
            raise ValueError('输入微带应是一个连通铜岛及三个端口')
        for port in net['ports']:
            node = port['net']
            widths = [net['graph'].components[c].params['W'] for c in net['graph'].net_to_comps[node]
                      if net['graph'].components[c].comp_type == 'TL' and 'bias' not in c.lower()]
            if node == port_net(net['graph'], 'bias'):
                widths = [net['graph'].components[c].params['W'] for c in net['graph'].net_to_comps[node]
                          if net['graph'].components[c].comp_type == 'TL']
            if not widths:
                raise ValueError(f'{node}: 无对应微带宽度')
            port['width'] = max(widths)
            for tee in junctions(net['graph']):
                if node == dst and tee['net'] == node and len(tee['main']) == 1:
                    port['x'] += tee['widths'][2] / 2
        board = apply_board_fillets(dict(networks=[net], polygons=net['polygons'],
            bounds=net['polygons'][0].bounds, name='Input_Network_3Port'))
        hfss_dir = Path(reuse_input).resolve() if reuse_input else folder
        script, input_s3p = write_hfss_script(board, hfss_dir, reuse=bool(reuse_input))
        if reuse_input:
            prior = json.loads((hfss_dir/'summary.json').read_text(encoding='utf8'))
            if prior.get('input_sha256') != digest(ip) or prior.get('input_s3p_sha256') != digest(input_s3p):
                raise ValueError('复用输入 S3P 与阶段三网表或摘要哈希不一致')
        if not reuse_input:
            print('输入 HFSS 三端口求解：', folder, flush=True)
            with (folder/'hfss_solver.log').open('w', encoding='utf8') as log:
                proc = subprocess.Popen([config.EM_EXE_PATH, '-ng', '-RunScriptAndExit', str(script)],
                    cwd=folder, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                started = time.monotonic()
                try:
                    while proc.poll() is None:
                        check_hfss_messages(folder)
                        if time.monotonic()-started > config.EM_TIMEOUT_SECONDS:
                            raise TimeoutError('HFSS 超时')
                        print(f'HFSS 已运行 {time.monotonic()-started:.0f} 秒', flush=True)
                        time.sleep(15)
                except BaseException:
                    if proc.poll() is None:
                        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True)
                    raise
            if proc.returncode:
                raise RuntimeError(f'HFSS 退出码 {proc.returncode}')
        check_hfss_messages(hfss_dir)
        report.update(input_qc=validate_touchstone(input_s3p, 3), input_delta_s=validate_convergence(hfss_dir),
                      input_s3p=str(input_s3p), input_s3p_sha256=digest(input_s3p))
        output = network_layout(op.read_text(encoding='utf8'), 'out', lumped_pads=False)
        outboard = dict(networks=[output])
        sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH,
            work_dir=str(folder/'ads_runs'), pin_start=config.PIN_DBM, pin_stop=config.PIN_DBM,
            hb_order=config.EM_HB_ORDER, clean_temp=False)
        # 此独立试验不允许现有求解器封装在许可失败时重启守护进程。
        import license_manager
        class StopOnLicenseFailure(BaseException):
            pass
        def stop_on_license_failure():
            raise StopOnLicenseFailure('ADS 许可检出失败，停止本次试验')
        license_manager.restart_license_daemon = stop_on_license_failure
        points = []
        for f in config.target_freqs():
            run_id = f'dual_em_{f:.6f}'
            out_text, out_map = board_hb_netlist(sim, outboard, output_s3p, ip, op, f, run_id=run_id)
            in_text, in_map = board_hb_netlist(sim, board, input_s3p, ip, op, f, run_id=run_id)
            marker = '#uselib "ckt", "S3P"\n"S3P":BOARD '
            in_extra = marker + in_text.split(marker, 1)[1]
            in_extra = in_extra.replace('"S3P":BOARD ', '"S3P":INPUT_EM ')
            in_extra = re.sub(r'\bEM(\d+)\b', r'IEM\1', in_extra)
            in_extra = in_extra.replace('EM_RF_', 'IN_EM_RF_').replace('EM_DC_REF_', 'IN_EM_DC_REF_')
            in_extra = re.sub(r'\bN_in_mat\b', 'IN_'+src, in_extra)
            in_extra = re.sub(r'\bN_gate\b', 'IN_'+dst, in_extra)
            for p in in_map['ports'].values():
                p['ads_node'] = {'N_in_mat': 'IN_'+src, 'N_gate': 'IN_'+dst}.get(p['ads_node'], p['ads_node'])
            out_text = '\n'.join(line for line in out_text.splitlines()
                if not re.match(r'^(MLIN|MSTEP|MTEE(?:_ADS)?):IN_', line))
            final = out_text + '\n' + in_extra
            (folder/(run_id+'.net')).write_text(final, encoding='utf8')
            result = sim.simulate_netlist(final, run_id=run_id)
            if not result.success:
                raise RuntimeError(f'ADS/HB {f} GHz 失败: {result.error_msg}')
            points.append(dict(freq_ghz=f, pae=result.pae_at_33, pout=result.pout_at_33,
                               pdc=result.pdc_at_33, gain=result.pout_at_33-config.PIN_DBM))
            report['points'] = points
            atomic_write_json(str(folder/'summary.json'), report)
            print(f'{f:.2f} GHz: PAE={result.pae_at_33:.2f}% Pout={result.pout_at_33:.2f} dBm', flush=True)
        report.update(state='DONE', input_ports=in_map['ports'], output_ports=out_map['ports'],
                      input_reference_nodes={'source':src, 'gate':dst}, points=points,
                      scope='separate input/output EM; no mutual board coupling')
    except BaseException as exc:
        report.update(state='PAUSED', error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        atomic_write_json(str(folder/'summary.json'), report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--reuse-input', help='复用已完成的输入 HFSS 工程目录（验证几何和求解设置）')
    main(parser.parse_args().reuse_input)
