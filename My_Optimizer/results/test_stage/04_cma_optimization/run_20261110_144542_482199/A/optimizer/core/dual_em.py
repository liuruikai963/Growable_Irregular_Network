"""输入三端口几何及双 S3P 回接，外置器件留在 ADS。"""
import re
from board_geometry import network_layout, apply_board_fillets
from network_contract import graph_from_netlist, port_net, junctions


def input_board(text):
    graph = graph_from_netlist(text, 'in')
    source, gate = port_net(graph, 'source'), port_net(graph, 'gate')
    def inner(terminal, kind):
        matches = [graph.comp_to_nets[c] for c in graph.net_to_comps[terminal]
                   if graph.components[c].comp_type == kind and '0' not in graph.comp_to_nets[c]]
        nodes = {next(n for n in ns if n != terminal) for ns in matches}
        if len(nodes) != 1: raise ValueError(f'{terminal}: 无法唯一确定{kind}另一端')
        return nodes.pop()
    src, dst = inner(source, 'C'), inner(gate, 'R')
    if not any(graph.components[c].comp_type == 'C' and set(graph.comp_to_nets[c]) == {gate, dst}
               for c in graph.net_to_comps[gate]):
        raise ValueError('栅极稳定 RC 并联关系不匹配')
    terminals={source,gate,src,dst,port_net(graph,'bias'),'0'}
    for cid,c in graph.components.items():
        if c.comp_type in ('C','R') and not set(graph.comp_to_nets[cid]) <= terminals:
            raise ValueError(f'{cid}: 集总器件不在输入三端口外部边界')
    lines = []
    for line in text.splitlines():
        if re.match(r'^\s*[CR]:', line): continue
        if re.match(r'^\s*Port:', line):
            fields = line.split(); num = int(re.search(r'Num=(\d+)', line)[1])
            if num in (1, 2): fields[1] = src if num == 1 else dst
            line = ' '.join(fields)
        lines.append(line)
    net = network_layout('\n'.join(lines)+'\n', 'in')
    if len(net['ports']) != 3 or len(net['polygons']) != 1: raise ValueError('输入微带必须为连通三端口')
    for p in net['ports']:
        node = p['net']; bias = node == port_net(net['graph'], 'bias')
        widths = [net['graph'].components[c].params['W'] for c in net['graph'].net_to_comps[node]
                  if net['graph'].components[c].comp_type == 'TL' and (bias or 'bias' not in c.lower())]
        if not widths: raise ValueError(f'{node}: 无微带宽度')
        p['width'] = max(widths)
        for tee in junctions(net['graph']):
            if node == dst and tee['net'] == node and len(tee['main']) == 1: p['x'] += tee['widths'][2]/2
    return apply_board_fillets(dict(networks=[net], polygons=net['polygons'], bounds=net['polygons'][0].bounds,
                                    name='Input_Network_3Port')), src, dst


def dual_hb_netlist(build, sim, input_board_data, output_board, input_s3p, output_s3p,
                    input_path, output_path, freq, src, dst, run_id):
    out, out_map = build(sim, output_board, output_s3p, input_path, output_path, freq, run_id=run_id)
    ins, in_map = build(sim, input_board_data, input_s3p, input_path, output_path, freq, run_id=run_id)
    marker = '#uselib "ckt", "S3P"\n"S3P":BOARD '
    extra = marker + ins.split(marker, 1)[1]
    extra = extra.replace('"S3P":BOARD ', '"S3P":INPUT_EM ')
    extra = re.sub(r'\bEM(\d+)\b', r'IEM\1', extra)
    extra = extra.replace('EM_RF_', 'IN_EM_RF_').replace('EM_DC_REF_', 'IN_EM_DC_REF_')
    extra = re.sub(r'\bN_in_mat\b', 'IN_'+src, extra)
    extra = re.sub(r'\bN_gate\b', 'IN_'+dst, extra)
    for p in in_map['ports'].values():
        p['ads_node'] = {'N_in_mat':'IN_'+src,'N_gate':'IN_'+dst}.get(p['ads_node'],p['ads_node'])
    out = '\n'.join(line for line in out.splitlines() if not re.match(r'^(MLIN|MSTEP|MTEE(?:_ADS)?|MSCROSS|MCROSO):IN_',line))
    return out+'\n'+extra, {'input':in_map,'output':out_map}
