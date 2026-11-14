"""固定外置骨架与空白生长区域审核图；只绘图，不调用求解器。"""
from pathlib import Path
import re
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon, Circle

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'My_Optimizer/results/design_scope_preview'
plt.rcParams.update({'font.sans-serif': ['Microsoft YaHei', 'SimHei', 'DejaVu Sans'],
                     'axes.unicode_minus': False, 'svg.fonttype': 'none'})



def draw_dc_connector(ax,x,y,scale=.78):
    first_patch=len(ax.patches);first_line=len(ax.lines)
    # Simplified translucent housing with two contacts and rear solder lands.
    edge='#647D82'
    for px in (x,x+.7):
        ax.add_patch(Rectangle((px-.17,7.87),.34,.43,fc='#9CBC95',ec='#5F805D',lw=.8,zorder=5))
    ax.add_patch(Rectangle((x-.40,8.12),1.50,1.52,
                          fc=(.60,.66,.68,.25),ec=edge,lw=1,zorder=7))
    ax.add_patch(Rectangle((x-.30,8.27),1.30,1.22,fc='none',ec=edge,lw=.7,zorder=8))
    for px in (x,x+.7):
        ax.add_patch(Rectangle((px-.09,8.02),.18,1.36,fc='#C4BFA6',ec=edge,lw=.7,zorder=8))
    for px in (x-.47,x+1.17):
        ax.add_patch(Rectangle((px-.10,8.30),.20,.24,fc='#BAC6C6',ec=edge,lw=.7,zorder=8))
    from matplotlib.transforms import Affine2D
    transform=Affine2D().translate(-x,-8.0).scale(scale).translate(x,y)+ax.transData
    for artist in list(ax.patches)[first_patch:]+list(ax.lines)[first_line:]:
        artist.set_transform(transform)

def draw():
    # 固定器件数值读取当前真实网表；区域内部不读取、不描绘微带拓扑。
    folder = ROOT / 'My_Optimizer/results'
    inp = (folder/'02_input_network/best_input_circuit.net').read_text(encoding='utf8')
    out = (folder/'01_output_network/best_3port_circuit.net').read_text(encoding='utf8')
    def value(text, name, kind='C'):
        return float(re.search(rf'^{kind}:{name}\s+.*?\b{kind}=([\d.eE+-]+)', text, re.M)[1])
    fig, ax = plt.subplots(figsize=(16, 7))
    fig.patch.set_facecolor('white'); ax.set(xlim=(0,24), ylim=(0,10)); ax.axis('off')
    ink, blue, red = '#263746', '#18658B', '#BC453A'
    def label(x,y,s,size=11,**kw):
        return ax.text(x,y,s,fontsize=size,color=ink,ha='center',va='center',**kw)
    def wire(points):
        ax.plot(*zip(*points), color=ink, lw=1.7, solid_capstyle='butt')
    def terminal(x,y):
        ax.plot(x,y,'o',ms=5,mfc='white',mec=blue,mew=1.4,zorder=5)
    def ground(x,y):
        for dy,w in ((0,.32),(-.13,.22),(-.26,.1)):
            wire([(x-w,y+dy),(x+w,y+dy)])
    def cap(x,y,name,val,vertical=False):
        if vertical:
            wire([(x-.3,y+.1),(x+.3,y+.1)]);wire([(x-.3,y-.1),(x+.3,y-.1)])
        else:
            wire([(x-.1,y-.3),(x-.1,y+.3)]);wire([(x+.1,y-.3),(x+.1,y+.3)])
        label(x,y+.7,f'{name}\n{val:g} pF',9)
    label(12,9.55,'PA 固定外置骨架与微带网络生长区域',19,weight='bold')
    label(12,8.94,'边框内留白：主干、支路、偏置微带及其接头均由算法生成',11)
    # 每侧拆成两个空白域；之间的线仅表示电气接口关系，不限定挂接位置。
    for x,side in ((3.3,'输入'),(15.4,'输出')):
        for bounds in ((x,2.8,4.4,2.1),(x+1.75,5.4,.9,2.0)):
            ax.add_patch(Rectangle(bounds[:2],bounds[2],bounds[3],facecolor='white',edgecolor=red,lw=2,linestyle=(0,(6,3))))
        label(x+2.2,2.35,side+'主干与支路生长区域',12,weight='bold')
        ax.text(x+1.55,6.4,side+'偏置微带\n生长区域',ha='right',va='center',fontsize=10,color=ink,weight='bold')
        wire([(x+2.2,4.9),(x+2.2,5.4)])
        for p in ((x,4),(x+4.4,4),(x+2.2,4.9),(x+2.2,5.4),(x+2.2,7.4)): terminal(*p)
    # 外置输入隔直及50欧姆接口。
    terminal(.55,4);label(.8,3.25,'RF 输入\n50 Ω',10)
    wire([(.55,4),(2.0,4)]); cap(2.1,4,'C_Block_In',value(inp,'C_Block_In'))
    wire([(2.2,4),(3.3,4)])
    # 真实并联RC稳定网络，位于输入设计域与晶体管之间。
    wire([(7.7,4),(8.35,4),(8.35,4.48),(9.1,4.48)])
    cap(9.2,4.48,'C_Stab',value(inp,'C_Stab'))
    wire([(9.3,4.48),(10.05,4.48),(10.05,4),(11,4)])
    wire([(8.35,4),(8.35,3.52),(8.85,3.52)])
    ax.add_patch(Rectangle((8.85,3.36),.7,.32,fc='#EDF2F5',ec=ink,lw=1.4))
    wire([(9.55,3.52),(10.05,3.52),(10.05,4)])
    label(9.2,2.52,f"R_Stab  {value(inp,'R_Stab','R'):g} Ω",10)
    label(9.2,1.85,'固定 RC 稳定网络',10)
    # 通用三端场效应功率器件符号，不绑定应用型号或具体封装。
    wire([(11,4),(11.75,4)])
    wire([(11.75,3.72),(11.75,4.28)])  # Gate
    wire([(12.05,3.45),(12.05,4.55)])  # Channel
    wire([(12.05,4.35),(12.7,4.35),(12.7,4),(13.5,4)])  # Drain
    wire([(12.05,3.65),(12.25,3.65),(12.25,2.75)])  # Source
    ground(12.25,2.75)
    label(11.4,4.35,'G',10);label(13.05,4.35,'D',10);label(12.5,3.25,'S',10)
    label(12.2,5.15,'三端功率晶体管',11,weight='bold')
    label(12.2,5.65,'器件型号由工况配置指定',9)
    wire([(13.5,4),(15.4,4)])
    # 外置输出隔直与50欧姆接口。
    wire([(19.8,4),(21,4)]);cap(21.1,4,'C_Block',value(out,'C_Block'))
    wire([(21.2,4),(23.1,4)]);terminal(23.1,4);label(23,3.25,'RF 输出\n50 Ω',10)
    # 偏置微带留在空白域内；只有外部供电连线和旁路电容预先确定。
    for x,name,source,text in ((5.5,'C_Bypass_Gate','VGS',inp),(17.6,'C_Bypass','VDD',out)):
        wire([(x,7.4),(x,8.45)]);terminal(x,8.45);label(x,8.85,source+' 电源接口',11,weight='bold')
        wire([(x,7.95),(x+1.25,7.95),(x+1.25,7.6)])
        cap(x+1.25,7.5,name,value(text,name),True)
        wire([(x+1.25,7.4),(x+1.25,7.1)]);ground(x+1.25,7.1)
    label(12,.85,'红色虚线框：可生长设计域    ·    深色器件与连线：固定外置骨架    ·    空心圆：区域/外部接口',10)
    label(12,.35,'设计范围示意，非 PCB 布局；区域留白不表示算法以断路网络运行。',9)
    # 无文字审核版：只显示电路、空白设计域和射频端口符号。
    for text in list(ax.texts):
        text.remove()
    for x, name in ((5.5, 'Input Matching'), (17.6, 'Output Matching')):
        label(x, 6.4, 'Bias', 11, weight='bold')
        label(x, 3.85, name, 15, weight='bold')
    # Match the interface style of the latest topology/layout figure.
    for x, direction in ((.55, -1), (23.1, 1)):
        for distance,length,height,color in ((0,.14,.18,'#D8DCCF'),(.14,.18,.86,'#C2C5D1'),
                (.32,.12,.52,'#B5B9C8'),(.44,.38,.62,'#D0D2DD'),(.82,.06,.48,'#B8BECD')):
            a=x+direction*distance;b=x+direction*(distance+length)
            ax.add_patch(Rectangle((min(a,b),4-height/2),abs(b-a),height,
                                  fc=color,ec='#535B85',lw=1,zorder=6))
        for dy in (-.28,.28):
            ax.add_patch(Circle((x+direction*.23,4+dy),.065,fc='white',ec='#6A7086',lw=.7,zorder=7))
    for x,supply in ((5.5,'VGS'),(17.6,'VDD')):
        draw_dc_connector(ax,x,8.45)
        wire([(x,8.45),(x,8.53)])
        gx=x+1.85
        wire([(x+.7*.78,8.45),(gx,8.45),(gx,8.95)])
        ground(gx,8.95)
        label(x+.27,10.01,supply+' / GND',9)

    # 固定接口微带只作电路示意，不标 TL 编号或视作真实焊盘尺寸。
    for x,y in ((1.35,4),(22.2,4),(5.5,8.2),(6.75,7.84),(17.6,8.2),(18.85,7.84)):
        size=.38
        ax.add_patch(Rectangle((x-size/2,y-size/2),size,size,fc='#E5AD5C',ec='#9B6227',lw=1,zorder=6))

    ax.set(xlim=(-.65,24.2),ylim=(2.35,10.25))
    fig.set_size_inches(16,5.1)
    OUT.mkdir(parents=True,exist_ok=True)
    for ext in ('png','svg'):
        fig.savefig(OUT/f'pa_growth_regions.{ext}',dpi=240,bbox_inches='tight',facecolor='white')
    plt.close(fig)
    print(OUT/'pa_growth_regions.png')



def draw_paper_composite():
    """Stack the scope above the existing paper lifecycle without altering either."""
    scope=plt.imread(OUT/'pa_growth_regions.png')
    lifecycle=plt.imread(ROOT/'paper_draft/zh/figures/Fig01_Lifecycle_Dual_Domain.png')
    images=[]
    for im in (scope,lifecycle):
        content=(im[:,:,:3]<.94).any(axis=2)
        rows=content.any(axis=1).nonzero()[0]
        cols=content.any(axis=0).nonzero()[0]
        images.append(im[max(0,rows[0]-8):rows[-1]+9,max(0,cols[0]-8):cols[-1]+9])
    scope,lifecycle=images
    ratios=[im.shape[0]/im.shape[1] for im in (scope,lifecycle)]
    fig,axes=plt.subplots(2,1,figsize=(16,16*sum(ratios)+1.1),
                          gridspec_kw={'height_ratios':ratios})
    fig.subplots_adjust(left=0,right=1,top=1,bottom=0,hspace=.18)
    for ax,im,letter in zip(axes,(scope,lifecycle),('a','b')):
        ax.imshow(im);ax.axis('off')
        ax.text(.005,.99,'('+letter+')',transform=ax.transAxes,ha='left',va='top',
                fontsize=12,weight='bold',color='#263746',bbox=dict(fc='white',ec='none',pad=2))
    fig.savefig(OUT/'Fig01_Growth_Scope_Lifecycle.png',dpi=260,bbox_inches='tight',pad_inches=.01,facecolor='white')
    plt.close(fig)

if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--output-dir',type=Path,default=OUT)
    parser.add_argument('--scope-only',action='store_true')
    args=parser.parse_args()
    OUT=args.output_dir
    draw()
    if not args.scope_only:
        draw_paper_composite()
