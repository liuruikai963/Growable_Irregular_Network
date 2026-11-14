' ======================================================================
' Ansys HFSS 2021 R1 Automation Script: V27_EM_Probe
' Technology: Rogers 4350B Substrate + 3-Port Continuous CSTL Copper Geometry
' Generated: 2026-10-21 22:37:59
' ======================================================================
Dim oAnsoftApp, oDesktop, oProject, oDesign, oEditor, oModule, oModuleSolve, oAnalysis
Set oAnsoftApp = CreateObject("Ansoft.ElectronicsDesktop")
Set oDesktop = oAnsoftApp.GetAppDesktop()
oDesktop.RestoreWindow

Set oProject = oDesktop.NewProject()
oProject.InsertDesign "HFSS", "V27_EM_Probe", "DrivenModal", ""
Set oDesign = oProject.SetActiveDesign("V27_EM_Probe")
Set oEditor = oDesign.SetActiveEditor("3D Modeler")
Set oModule = oDesign.GetModule("BoundarySetup")

' --- 1. 使用 HFSS 系统内置高频基板材料 (rogers RO4350 (tm)) ---

' --- 2. 创建介质基板 Box ---
oEditor.CreateBox Array("NAME:BoxParameters", _
  "XPosition:=", "-6.000mm", "YPosition:=", "-10.710mm", "ZPosition:=", "0mm", _
  "XSize:=", "25.350mm", "YSize:=", "27.510mm", "ZSize:=", "0.762mm"), _
  Array("NAME:Attributes", "Name:=", "Substrate", "MaterialValue:=", """rogers RO4350 (tm)""", "SolveInside:=", true)

' --- 3. 创建地平面 (Ground Plane) 并赋予真实铜箔有限电导率与金属厚度损耗 ---
oEditor.CreateRectangle Array("NAME:RectangleParameters", _
  "IsCovered:=", true, "XStart:=", "-6.000mm", "YStart:=", "-10.710mm", "ZStart:=", "0mm", _
  "Width:=", "25.350mm", "Height:=", "27.510mm", "WhichAxis:=", "Z"), _
  Array("NAME:Attributes", "Name:=", "GND_Plane", "MaterialValue:=", """copper""", "SolveInside:=", false)
oModule.AssignFiniteCond Array("NAME:FiniteCond_GND", _
  "Objects:=", Array("GND_Plane"), _
  "UseMaterial:=", false, _
  "Conductivity:=", "58130000", _
  "Permeability:=", "1", _
  "UseThickness:=", true, _
  "Thickness:=", "0.035mm", _
  "Roughness:=", "0um", _
  "InfGroundPlane:=", false)

' --- 4. 绘制 CSTL 主干流线型微带闭合多边形 ---
oEditor.CreatePolyline Array("NAME:PolylineParameters", _
  "IsPolylineCovered:=", true, _
  "IsPolylineClosed:=", true, _
  Array("NAME:PolylinePoints", _
    Array("NAME:PLPoint", "X:=", "0.0000mm", "Y:=", "-1.7100mm", "Z:=", "0.762mm"), _
    Array("NAME:PLPoint", "X:=", "6.4720mm", "Y:=", "-1.7100mm", "Z:=", "0.762mm"), _
    Array("NAME:PLPoint", "X:=", "6.4720mm", "Y:=", "-1.4720mm", "Z:=", "0.762mm"), _
    Array("NAME:PLPoint", "X:=", "13.3540mm", "Y:=", "-1.4720mm", "Z:=", "0.762mm"), _
    Array("NAME:PLPoint", "X:=", "13.3540mm", "Y:=", "1.4720mm", "Z:=", "0.762mm"), _
    Array("NAME:PLPoint", "X:=", "6.4720mm", "Y:=", "1.4720mm", "Z:=", "0.762mm"), _
    Array("NAME:PLPoint", "X:=", "6.4720mm", "Y:=", "1.7100mm", "Z:=", "0.762mm"), _
    Array("NAME:PLPoint", "X:=", "0.0000mm", "Y:=", "1.7100mm", "Z:=", "0.762mm")), _
  Array("NAME:PolylineSegments", _
    Array("NAME:PLSegment", "SegmentType:=", "Line", "StartIndex:=", 0, "NoOfPoints:=", 2), _
    Array("NAME:PLSegment", "SegmentType:=", "Line", "StartIndex:=", 1, "NoOfPoints:=", 2), _
    Array("NAME:PLSegment", "SegmentType:=", "Line", "StartIndex:=", 2, "NoOfPoints:=", 2), _
    Array("NAME:PLSegment", "SegmentType:=", "Line", "StartIndex:=", 3, "NoOfPoints:=", 2), _
    Array("NAME:PLSegment", "SegmentType:=", "Line", "StartIndex:=", 4, "NoOfPoints:=", 2), _
    Array("NAME:PLSegment", "SegmentType:=", "Line", "StartIndex:=", 5, "NoOfPoints:=", 2), _
    Array("NAME:PLSegment", "SegmentType:=", "Line", "StartIndex:=", 6, "NoOfPoints:=", 2), _
    Array("NAME:PLSegment", "SegmentType:=", "Line", "StartIndex:=", 7, "NoOfPoints:=", 2))), _
  Array("NAME:Attributes", "Name:=", "TL_Main_CSTL", "MaterialValue:=", """copper""", "SolveInside:=", false)

' --- 绘制偏置线分段 TL_Bias_Sec_1 ---
oEditor.CreateRectangle Array("NAME:RectangleParameters", _
  "IsCovered:=", true, "XStart:=", "2.4625mm", "YStart:=", "1.6600mm", "ZStart:=", "0.762mm", _
  "Width:=", "1.2720mm", "Height:=", "10.6890mm", "WhichAxis:=", "Z"), _
  Array("NAME:Attributes", "Name:=", "TL_Bias_Sec_1", "MaterialValue:=", """copper""", "SolveInside:=", false)

' --- 绘制偏置线分段 TL_Bias_Sec_2 ---
oEditor.CreateRectangle Array("NAME:RectangleParameters", _
  "IsCovered:=", true, "XStart:=", "0.0000mm", "YStart:=", "12.2990mm", "ZStart:=", "0.762mm", _
  "Width:=", "6.1970mm", "Height:=", "0.5040mm", "WhichAxis:=", "Z"), _
  Array("NAME:Attributes", "Name:=", "TL_Bias_Sec_2", "MaterialValue:=", """copper""", "SolveInside:=", false)

' 布尔合并所有微带铜箔并赋予真实有限电导率损耗
oEditor.Unite Array("NAME:Selections", "Selections:=", "TL_Main_CSTL,TL_Bias_Sec_1,TL_Bias_Sec_2"), _
  Array("NAME:UniteParameters", "KeepOriginals:=", false)
oModule.AssignFiniteCond Array("NAME:FiniteCond_Trace", _
  "Objects:=", Array("TL_Main_CSTL"), _
  "UseMaterial:=", false, _
  "Conductivity:=", "58130000", _
  "Permeability:=", "1", _
  "UseThickness:=", true, _
  "Thickness:=", "0.035mm", _
  "Roughness:=", "0um", _
  "InfGroundPlane:=", false)

' --- 5. 定义三端口集总端口 (Lumped Ports) ---
' 5.1 Port 1: Drain 漏极输入端口
oEditor.CreateRectangle Array("NAME:RectangleParameters", _
  "IsCovered:=", true, "XStart:=", "0mm", "YStart:=", "-1.7100mm", "ZStart:=", "0mm", _
  "Width:=", "3.4200mm", "Height:=", "0.762mm", "WhichAxis:=", "X"), _
  Array("NAME:Attributes", "Name:=", "Port1_Sheet", "MaterialValue:=", """vacuum""", "SolveInside:=", true)
oModule.AssignLumpedPort Array("NAME:P1_Drain", _
  "Objects:=", Array("Port1_Sheet"), "RenormalizeAllTerminals:=", true, _
  Array("NAME:Modes", Array("NAME:Mode1", "ModeNum:=", 1, "UseIntLine:=", true, _
    Array("NAME:IntLine", "Start:=", Array("0mm", "0mm", "0mm"), "End:=", Array("0mm", "0mm", "0.762mm")), _
    "CharImp:=", "Zpi")), _
  "ShowReporterFilter:=", false, "ReporterFilter:=", Array(true), "FullResistance:=", "50ohm", "FullReactance:=", "0ohm")

' 5.2 Port 2: RF_Out 输出端口
oEditor.CreateRectangle Array("NAME:RectangleParameters", _
  "IsCovered:=", true, "XStart:=", "13.3540mm", "YStart:=", "-1.4720mm", "ZStart:=", "0mm", _
  "Width:=", "2.9440mm", "Height:=", "0.762mm", "WhichAxis:=", "X"), _
  Array("NAME:Attributes", "Name:=", "Port2_Sheet", "MaterialValue:=", """vacuum""", "SolveInside:=", true)
oModule.AssignLumpedPort Array("NAME:P2_RF", _
  "Objects:=", Array("Port2_Sheet"), "RenormalizeAllTerminals:=", true, _
  Array("NAME:Modes", Array("NAME:Mode1", "ModeNum:=", 1, "UseIntLine:=", true, _
    Array("NAME:IntLine", "Start:=", Array("13.3540mm", "0mm", "0mm"), "End:=", Array("13.3540mm", "0mm", "0.762mm")), _
    "CharImp:=", "Zpi")), _
  "ShowReporterFilter:=", false, "ReporterFilter:=", Array(true), "FullResistance:=", "50ohm", "FullReactance:=", "0ohm")

' 5.3 Port 3: VDD 电源端口
oEditor.CreateRectangle Array("NAME:RectangleParameters", _
  "IsCovered:=", true, "XStart:=", "0.0000mm", "YStart:=", "12.8030mm", "ZStart:=", "0mm", _
  "Width:=", "0.762mm", "Height:=", "6.1970mm", "WhichAxis:=", "Y"), _
  Array("NAME:Attributes", "Name:=", "Port3_Sheet", "MaterialValue:=", """vacuum""", "SolveInside:=", true)
oModule.AssignLumpedPort Array("NAME:P3_VDD", _
  "Objects:=", Array("Port3_Sheet"), "RenormalizeAllTerminals:=", true, _
  Array("NAME:Modes", Array("NAME:Mode1", "ModeNum:=", 1, "UseIntLine:=", true, _
    Array("NAME:IntLine", "Start:=", Array("3.0985mm", "12.8030mm", "0mm"), "End:=", Array("3.0985mm", "12.8030mm", "0.762mm")), _
    "CharImp:=", "Zpi")), _
  "ShowReporterFilter:=", false, "ReporterFilter:=", Array(true), "FullResistance:=", "50ohm", "FullReactance:=", "0ohm")

' --- 6. 空气盒子与辐射边界 ---
oEditor.CreateBox Array("NAME:BoxParameters", _
  "XPosition:=", "-11.000mm", "YPosition:=", "-15.710mm", "ZPosition:=", "-5mm", _
  "XSize:=", "35.350mm", "YSize:=", "37.510mm", "ZSize:=", "15.762mm"), _
  Array("NAME:Attributes", "Name:=", "AirBox", "Transparency:=", 0.9, "MaterialValue:=", """air""", "SolveInside:=", true)
oModule.AssignRadiation Array("NAME:Rad_Air", "Objects:=", Array("AirBox"))

' --- 7. 求解设置与宽带扫频 ---
Set oAnalysis = oDesign.GetModule("AnalysisSetup")
oAnalysis.InsertSetup "HfssDriven", Array("NAME:Setup1", _
  "Frequency:=", "24.00GHz", _
  "MaxDeltaS:=", 0.02, _
  "MaximumPasses:=", 12)

oAnalysis.InsertFrequencySweep "Setup1", Array("NAME:Sweep1", _
  "Type:=", "Interpolating", _
  "StartFreq:=", "1.95GHz", _
  "StopFreq:=", "24.00GHz", _
  "StepSize:=", "0.050GHz")

' --- 8. 执行求解与导出 S3P ---
oDesign.Analyze "Setup1"
oDesign.ExportConvergence "Setup1", "", "D:/study/research/project/HFSS/Growable_Irregular_Network/work/v27_execution/20261021_220923/em_probe/probe.s3p.convergence.txt"
Set oModuleSolve = oDesign.GetModule("Solutions")
oModuleSolve.ExportNetworkData "", Array("Setup1:Sweep1"), 3, "D:/study/research/project/HFSS/Growable_Irregular_Network/work/v27_execution/20261021_220923/em_probe/probe.s3p", Array("All"), true, 50, "S", -1, 0, 15, true, false, false
oProject.SaveAs "D:/study/research/project/HFSS/Growable_Irregular_Network/work/v27_execution/20261021_220923/em_probe/probe.aedt", true
' 完成!