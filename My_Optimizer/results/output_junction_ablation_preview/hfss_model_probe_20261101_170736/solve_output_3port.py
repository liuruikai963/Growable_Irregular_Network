RESULT_PATH='D:\\study\\research\\project\\HFSS\\Growable_Irregular_Network\\My_Optimizer\\results\\output_junction_ablation_preview\\hfss_model_probe_20261101_170736\\validation_result.txt'
# -*- coding: utf-8 -*-
ER=3.66
TAND=0.0037
H=0.762
T=0.035
COND=58130000.0
MARGIN=10.0
AIR=28.826197884615386
FMIN=2.6
FMAX=16.0
FSTEP=0.05
DELTA=0.02
PASSES=12
DATA_PATH='D:\\study\\research\\project\\HFSS\\Growable_Irregular_Network\\My_Optimizer\\results\\output_junction_ablation_preview\\hfss_model_probe_20261101_170736\\board_geometry.json'
CONVERGED_PASSES=1
INTERP_TOL=0.5
TIMING_PATH='D:\\study\\research\\project\\HFSS\\Growable_Irregular_Network\\My_Optimizer\\results\\output_junction_ablation_preview\\hfss_model_probe_20261101_170736\\hfss_timings.json'
PROJECT_NAME='BiasAlignment_Preview'
PROJECT_PATH='D:\\study\\research\\project\\HFSS\\Growable_Irregular_Network\\My_Optimizer\\results\\output_junction_ablation_preview\\hfss_model_probe_20261101_170736\\BiasAlignment_Preview.aedt'
CONVERGENCE_PATH='D:\\study\\research\\project\\HFSS\\Growable_Irregular_Network\\My_Optimizer\\results\\output_junction_ablation_preview\\hfss_model_probe_20261101_170736\\convergence.csv'
SNP_PATH='D:\\study\\research\\project\\HFSS\\Growable_Irregular_Network\\My_Optimizer\\results\\output_junction_ablation_preview\\hfss_model_probe_20261101_170736\\BiasAlignment_Preview.s3p'
import ScriptEnv,json,time
model_started=time.time()
ScriptEnv.Initialize("Ansoft.ElectronicsDesktop")
oDesktop.RestoreWindow()
project=oDesktop.NewProject()
project.InsertDesign("HFSS",PROJECT_NAME,"DrivenModal","")
design=project.SetActiveDesign(PROJECT_NAME)
editor=design.SetActiveEditor("3D Modeler")
editor.SetModelUnits(["NAME:Units Parameter","Units:=","mm","Rescale:=",False])
bound=design.GetModule("BoundarySetup")
material=project.GetDefinitionManager()
material.AddMaterial(["NAME:BoardSubstrate","CoordinateSystemType:=","Cartesian","BulkOrSurfaceType:=",1,
    ["NAME:PhysicsTypes","set:=",["Electromagnetic"]],"permittivity:=",str(ER),"dielectric_loss_tangent:=",str(TAND)])
with open(DATA_PATH) as handle: data=json.load(handle)
x0,y0,x1,y1=data["bounds"]
x0-=MARGIN;y0-=MARGIN;x1+=MARGIN;y1+=MARGIN

def attrs(name,mat,solve):
    return ["NAME:Attributes","Name:=",name,"MaterialValue:=",'"'+mat+'"',"SolveInside:=",solve]
def box(name,x,y,z,dx,dy,dz,mat):
    editor.CreateBox(["NAME:BoxParameters","XPosition:=",str(x)+"mm","YPosition:=",str(y)+"mm","ZPosition:=",str(z)+"mm",
        "XSize:=",str(dx)+"mm","YSize:=",str(dy)+"mm","ZSize:=",str(dz)+"mm"],attrs(name,mat,True))
def rectangle(name,x,y,z,w,h,axis,mat="vacuum"):
    editor.CreateRectangle(["NAME:RectangleParameters","IsCovered:=",True,"XStart:=",str(x)+"mm","YStart:=",str(y)+"mm",
        "ZStart:=",str(z)+"mm","Width:=",str(w)+"mm","Height:=",str(h)+"mm","WhichAxis:=",axis],attrs(name,mat,mat in ("vacuum","air")))
def conductor(name):
    bound.AssignFiniteCond(["NAME:Cond_"+name,"Objects:=",[name],"UseMaterial:=",False,"Conductivity:=",str(COND),
        "Permeability:=","1","UseThickness:=",True,"Thickness:=",str(T)+"mm","Roughness:=","0um","InfGroundPlane:=",False])
box("Substrate",x0,y0,0,x1-x0,y1-y0,H,"BoardSubstrate")
rectangle("Ground",x0,y0,0,x1-x0,y1-y0,"Z","copper");conductor("Ground")
def polygon(name,points):
    # 闭合多边形的末点等于首点；HFSS closed polyline 自动封闭。
    points=points if points[-1]==points[0] else points+[points[0]]
    p=["NAME:PolylinePoints"]
    for x,y in points: p.append(["NAME:PLPoint","X:=",str(x)+"mm","Y:=",str(y)+"mm","Z:=",str(H)+"mm"])
    seg=["NAME:PolylineSegments"]
    for k in range(len(points)-1): seg.append(["NAME:PLSegment","SegmentType:=","Line","StartIndex:=",k,"NoOfPoints:=",2])
    editor.CreatePolyline(["NAME:PolylineParameters","IsPolylineCovered:=",True,"IsPolylineClosed:=",True,p,seg],attrs(name,"copper",False))
for index,points in enumerate(data["polygons"]):
    name="Copper_"+str(index)
    polygon(name,points)
    tools=[]
    for k,hole in enumerate(data['holes'][index]):
        tool='Void_'+str(index)+'_'+str(k);polygon(tool,hole);tools.append(tool)
    if tools:
        editor.Subtract(['NAME:Selections','Blank Parts:=',name,'Tool Parts:=',','.join(tools)],
            ['NAME:SubtractParameters','KeepOriginals:=',False])
    conductor(name)
for index,pad in enumerate(data["ground_pads"]):
    name="GroundPad_"+str(index)
    rectangle(name,pad["x"]-pad["width"]/2,pad["y"]-pad["length"]/2,H,pad["width"],pad["length"],"Z","copper");conductor(name)
    editor.CreateCylinder(["NAME:CylinderParameters","XCenter:=",str(pad["x"])+"mm","YCenter:=",str(pad["y"])+"mm",
        "ZCenter:=","0mm","Radius:=",str(min(pad["width"],pad["length"])/4)+"mm","Height:=",str(H)+"mm",
        "WhichAxis:=","Z","NumSides:=","0"],attrs("GroundVia_"+str(index),"copper",False))
for index,p in enumerate(data["ports"]):
    name="PortSheet_"+str(index+1);x=p["x"];y=p["y"];w=p["width"]
    if p["axis"]=="X": rectangle(name,x,y-w/2,0,w,H,"X")
    else: rectangle(name,x-w/2,y,0,H,w,"Y")
    bound.AssignLumpedPort(["NAME:P"+str(index+1),"Objects:=",[name],"RenormalizeAllTerminals:=",True,
        "DoDeembed:=",False,["NAME:Modes",["NAME:Mode1","ModeNum:=",1,"UseIntLine:=",True,
        ["NAME:IntLine","Start:=",[str(x)+"mm",str(y)+"mm","0mm"],"End:=",[str(x)+"mm",str(y)+"mm",str(H)+"mm"],
        "Coordinate System:=","Global"],"AlignmentGroup:=",0,"CharImp:=","Zpi","RenormImp:=","50ohm"]],
        "ShowReporterFilter:=",False,"ReporterFilter:=",[True],"Impedance:=","50ohm"])
box("Air",x0-AIR,y0-AIR,-AIR,x1-x0+2*AIR,y1-y0+2*AIR,H+2*AIR,"air")
bound.AssignRadiation(["NAME:Radiation","Objects:=",["Air"]])
analysis=design.GetModule("AnalysisSetup")
analysis.InsertSetup("HfssDriven",["NAME:Setup1","Frequency:=",str(FMAX)+"GHz","MaxDeltaS:=",DELTA,
    "MaximumPasses:=",PASSES,"MinimumPasses:=",2,"MinimumConvergedPasses:=",CONVERGED_PASSES])
analysis.InsertFrequencySweep("Setup1",["NAME:Sweep1","IsEnabled:=",True,"Type:=","Interpolating",
    "RangeType:=","LinearStep","RangeStart:=",str(FMIN)+"GHz","RangeEnd:=",str(FMAX)+"GHz",
    "RangeStep:=",str(FSTEP)+"GHz","SaveFields:=",False,"InterpTolerance:=",INTERP_TOL,"InterpMaxSolns:=",500])
project.SaveAs(PROJECT_PATH,True)
validation = design.ValidateDesign()
project.Save()
with open(RESULT_PATH, "w") as f:
    f.write("ValidateDesign=" + str(validation))
print("MODEL_VALIDATION_COMPLETED " + str(validation))
