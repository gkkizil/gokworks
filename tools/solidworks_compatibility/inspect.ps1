param([Parameter(Mandatory=$true)][string]$References,
      [Parameter(Mandatory=$true)][string]$Output,
      [Parameter(Mandatory=$true)][string]$Repository)
$ErrorActionPreference = 'Stop'
$framework = [Runtime.InteropServices.RuntimeEnvironment]::GetRuntimeDirectory()
New-Item -ItemType Directory -Path $Output -Force | Out-Null
Add-Type -TypeDefinition ([IO.File]::ReadAllText((Join-Path $PSScriptRoot 'InspectInterop.cs'))) -ReferencedAssemblies @('System.dll','System.Core.dll','System.Web.Extensions.dll')
[InspectInterop]::Run($References, (Join-Path $Output 'metadata.json'))
$sources = @('modules/shaft_generator/interop/ShaftHost.cs',
             'modules/shaft_generator/interop/ShaftDrawingHost.cs',
             'modules/naming/interop/PackAndGoHost.cs')
$results = @()
foreach ($source in $sources) {
    $destination = Join-Path $Output ([IO.Path]::GetFileNameWithoutExtension($source)+'.dll')
    $arguments = @('/nologo','/target:library','/langversion:5','/warnaserror+',('/out:'+$destination),
        ('/r:'+(Join-Path $References 'SolidWorks.Interop.sldworks.dll')),
        ('/r:'+(Join-Path $References 'SolidWorks.Interop.swconst.dll')),
        ('/r:'+(Join-Path $framework 'System.Web.Extensions.dll')), (Join-Path $Repository $source))
    $log = & (Join-Path $framework 'csc.exe') @arguments 2>&1
    $results += [pscustomobject]@{source=$source;passed=($LASTEXITCODE -eq 0);output=($log -join "`n")}
}
$results | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $Output 'compile.json') -Encoding utf8
if ($results.Where({-not $_.passed}).Count -gt 0) { throw 'Shipping C# host compilation failed. See compile.json.' }
