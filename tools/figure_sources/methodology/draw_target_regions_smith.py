"""One Smith chart of five measured load-pull target regions; no solver calls."""
from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon, Patch
from shapely.geometry import box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT/'My_Optimizer/core/broadband_zopt_trajectory.json'
OUT = ROOT/'My_Optimizer/results/design_scope_preview'
COLORS = ['#0072B2','#D55E00','#009E73','#CC79A7','#9B7400']


def gamma(z):
    return (z-50)/(z+50)


def grid(ax):
    clip = Circle((0,0),1,fc='white',ec='#586776',lw=1.1)
    ax.add_patch(clip)
    for r in (.2,.5,1,2,5):
        ax.add_patch(Circle((r/(1+r),0),1/(1+r),fill=False,ec='#D9DFE5',lw=.65))
    for x in (.2,.5,1,2,5):
        for sign in (-1,1):
            arc=Circle((1,sign/x),1/x,fill=False,ec='#D9DFE5',lw=.65)
            ax.add_patch(arc);arc.set_clip_path(clip)
    ax.plot([-1,1],[0,0],color='#C4CDD5',lw=.7)
    ax.set_aspect('equal');ax.axis('off')


def draw():
    data=json.loads(SOURCE.read_text(encoding='utf8'))
    plt.rcParams.update({'font.family':'DejaVu Sans','svg.fonttype':'none'})
    fig,ax=plt.subplots(figsize=(9,8),facecolor='white')
    grid(ax);ax.set(xlim=(-1.08,1.08),ylim=(-1.08,1.08))
    zoom=ax.inset_axes([.58,.55,.40,.40]);grid(zoom)
    points=[];legend=[]
    for index,(entry,color) in enumerate(zip(data['trajectory'],COLORS),1):
        samples={(round(s['r'],8),round(s['x'],8)) for s in entry['region']}
        step=float(data['metadata']['grid_step_ohm'])
        # Fill only complete measured grid cells: no convex hull across missing samples.
        cells=[box(r,x,r+step,x+step) for r,x in samples
               if all((round(a,8),round(b,8)) in samples for a,b in
                      ((r+step,x),(r,x+step),(r+step,x+step)))]
        geom=unary_union(cells)
        polygons=list(geom.geoms) if hasattr(geom,'geoms') else [geom]
        z=np.array([complex(r,x) for r,x in sorted(samples)])
        g=gamma(z);points.extend(g)
        for panel in (ax,zoom):
            for poly in polygons:
                if poly.is_empty: continue
                xy=np.array(poly.exterior.coords)
                boundary=gamma(xy[:,0]+1j*xy[:,1])
                panel.add_patch(Polygon(np.c_[boundary.real,boundary.imag],fc=color,ec=color,lw=1.3,alpha=.20))
                panel.plot(boundary.real,boundary.imag,color=color,lw=1.15)
            panel.scatter(g.real,g.imag,s=3,color=color,alpha=.3,zorder=4)
        legend.append(Patch(fc=color,ec=color,alpha=.65,label=rf'$f_{index}$'))
    reals=np.real(points);imags=np.imag(points)
    zoom.set(xlim=(min(reals)-.025,max(reals)+.025),ylim=(min(imags)-.025,max(imags)+.025))
    zoom.set_title('Target regions · enlarged',fontsize=11,pad=10)
    ax.indicate_inset_zoom(zoom,edgecolor='#788896',alpha=.7)
    ax.legend(handles=legend,loc='lower right',frameon=False,fontsize=11)
    ax.set_title('Five-frequency target impedance regions',fontsize=17,pad=14)
    fig.text(.5,.06,r'$f_1<f_2<f_3<f_4<f_5$'+'  |  Illustrative target regions',ha='center',fontsize=10,color='#526474')
    OUT.mkdir(parents=True,exist_ok=True)
    for ext in ('png','svg'):
        fig.savefig(OUT/f'target_regions_smith.{ext}',dpi=260,bbox_inches='tight')
    plt.close(fig)


if __name__=='__main__':
    draw()
