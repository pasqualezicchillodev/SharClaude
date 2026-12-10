# Build the standalone executable with PyInstaller: dist\SharClaude\SharClaude.exe (one-folder, windowed).
# build\ and dist\ are gitignored. Usage: .\build.ps1   (requires PyInstaller: pip install pyinstaller)
# The executable replaces "pythonw mascotte.pyw"; Claude Code hooks still invoke Python and hook.py.
$ErrorActionPreference = 'Stop'

$excludes = @(
    'numpy', 'tkinter', 'unittest', 'pytest',
    'PySide6.Qt3DAnimation', 'PySide6.Qt3DCore', 'PySide6.Qt3DExtras',
    'PySide6.Qt3DInput', 'PySide6.Qt3DLogic', 'PySide6.Qt3DRender',
    'PySide6.QtBluetooth', 'PySide6.QtCharts', 'PySide6.QtConcurrent',
    'PySide6.QtDataVisualization', 'PySide6.QtDBus', 'PySide6.QtDesigner',
    'PySide6.QtGraphs', 'PySide6.QtGraphsWidgets', 'PySide6.QtHelp',
    'PySide6.QtHttpServer', 'PySide6.QtLocation', 'PySide6.QtMultimedia',
    'PySide6.QtMultimediaWidgets', 'PySide6.QtNfc', 'PySide6.QtPdf',
    'PySide6.QtPdfWidgets', 'PySide6.QtQuick3D', 'PySide6.QtQuickControls2',
    'PySide6.QtQuickTest', 'PySide6.QtRemoteObjects', 'PySide6.QtScxml',
    'PySide6.QtSensors', 'PySide6.QtSerialBus', 'PySide6.QtSerialPort',
    'PySide6.QtSpatialAudio', 'PySide6.QtSql', 'PySide6.QtStateMachine',
    'PySide6.QtSvg', 'PySide6.QtSvgWidgets', 'PySide6.QtTest',
    'PySide6.QtTextToSpeech', 'PySide6.QtUiTools', 'PySide6.QtWebSockets',
    'PySide6.QtWebView', 'PySide6.QtXml'
)
$excludeArgs = foreach ($m in $excludes) { '--exclude-module'; $m }

# PyInstaller logs warnings on stderr (6.19 even hits a logging bug in its QtQml hook). Windows PowerShell 5.1
# turns any native stderr output into a terminating error under 'Stop', so relax it for this call and
# trust the exit code instead.
$ErrorActionPreference = 'Continue'
& python -m PyInstaller --noconfirm --clean --windowed --name SharClaude `
    --distpath "$PSScriptRoot\dist" --workpath "$PSScriptRoot\build" --specpath "$PSScriptRoot\build" `
    @excludeArgs `
    --add-data "$PSScriptRoot\ui;ui" "$PSScriptRoot\mascotte.pyw" 2>&1 | ForEach-Object { "$_" }
$pyiExit = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($pyiExit -ne 0) { Write-Error "PyInstaller failed with exit code $pyiExit"; exit $pyiExit }
if (-not (Test-Path "$PSScriptRoot\dist\SharClaude\SharClaude.exe")) { Write-Error 'SharClaude.exe was not produced'; exit 1 }

$distDir = Join-Path $PSScriptRoot 'dist\SharClaude'
$qtDir = Join-Path $distDir '_internal\PySide6'

# Prune debug resources, DevTools pak, non-English locales, unused QML, and unused Qt6 DLLs.
$resourcesDir = Join-Path $qtDir 'resources'
if (Test-Path $resourcesDir) {
    Get-ChildItem $resourcesDir -File | Where-Object {
        $_.Name -like '*.debug.pak' -or $_.Name -like '*.debug.bin' -or $_.Name -eq 'qtwebengine_devtools_resources.pak'
    } | Remove-Item -Force
}

$translationsDir = Join-Path $qtDir 'translations'
if (Test-Path $translationsDir) {
    Get-ChildItem $translationsDir -Filter '*.qm' -File | Remove-Item -Force
    $localesDir = Join-Path $translationsDir 'qtwebengine_locales'
    if (Test-Path $localesDir) {
        Get-ChildItem $localesDir -Filter '*.pak' -File | Where-Object { $_.Name -ne 'en-US.pak' } | Remove-Item -Force
    }
}

$qmlDir = Join-Path $qtDir 'qml'
if (Test-Path $qmlDir) {
    Remove-Item $qmlDir -Recurse -Force
}

$unusedDllPatterns = @(
    'Qt6Quick3D*.dll', 'Qt6QuickControls2*.dll', 'Qt6QuickDialogs2*.dll',
    'Qt6QuickTemplates2.dll', 'Qt6LabsStyleKit.dll', 'Qt6Graphs.dll',
    'Qt6Charts.dll', 'Qt63D*.dll', 'Qt6Location.dll', 'Qt6ShaderTools.dll'
)
foreach ($pattern in $unusedDllPatterns) {
    Get-ChildItem $qtDir -Filter $pattern -File -ErrorAction SilentlyContinue | Remove-Item -Force
}

# Include both the project MIT license and Coucou's MIT attribution alongside the executable.
Copy-Item "$PSScriptRoot\LICENSE" $distDir
Copy-Item "$PSScriptRoot\LICENSE-COUCOU.txt" $distDir

$sizeMb = [math]::Round(((Get-ChildItem $distDir -Recurse -File | Measure-Object Length -Sum).Sum / 1MB), 1)
Write-Host "Built: $distDir\SharClaude.exe ($sizeMb MB)"
