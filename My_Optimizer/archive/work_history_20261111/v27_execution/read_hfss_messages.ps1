$app = [Runtime.InteropServices.Marshal]::GetActiveObject('Ansoft.ElectronicsDesktop')
$desk = $app.GetAppDesktop()
$desk.GetProjectList()
$desk.GetMessages('', '', 0)
