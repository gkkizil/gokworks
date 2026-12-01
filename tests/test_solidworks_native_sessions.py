"""Real Windows ROT binding for standalone C# clients; no CAD object is created."""

import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.skipif(sys.platform!='win32' or not os.environ.get('GOKWORKS_SHAFT_TEST_INTEROP'),
                   reason='Windows and explicitly supplied interop compile references required.')
@pytest.mark.parametrize('source,host',[
    ('modules/shaft_generator/interop/ShaftHost.cs','Gokworks.ShaftInterop.Host'),
    ('modules/shaft_generator/interop/ShaftDrawingHost.cs','Gokworks.ShaftInterop.DrawingHost'),
    ('modules/naming/interop/PackAndGoHost.cs','Gokworks.PackAndGoInterop.Host'),
])
def test_native_client_binds_the_requested_pid_moniker_before_generic_registration(source,host):
    root=Path(__file__).resolve().parents[1]
    library=Path(os.environ['GOKWORKS_SHAFT_TEST_INTEROP']).resolve()
    powershell=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    script=r'''
$ErrorActionPreference='Stop'
[Reflection.Assembly]::LoadFrom($env:GOKWORKS_TEST_INTEROP)|Out-Null
$constants=[IO.Path]::Combine([IO.Path]::GetDirectoryName($env:GOKWORKS_TEST_INTEROP),'SolidWorks.Interop.swconst.dll')
[Reflection.Assembly]::LoadFrom($constants)|Out-Null
$references=@($env:GOKWORKS_TEST_INTEROP,$constants,'System.dll','System.Core.dll','System.Web.Extensions.dll')
$facade=[IO.Path]::Combine([Runtime.InteropServices.RuntimeEnvironment]::GetRuntimeDirectory(),'Facades/netstandard.dll')
if([IO.File]::Exists($facade)){$references+=$facade}
Add-Type -TypeDefinition ([IO.File]::ReadAllText($env:GOKWORKS_TEST_HOST_SOURCE)) -ReferencedAssemblies $references
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
namespace Gokworks.ProcessLookupTest {
 [ComVisible(true),ClassInterface(ClassInterfaceType.AutoDispatch)] public class Marker {}
 public static class Probe {
  [DllImport("ole32.dll",PreserveSig=false)] public static extern void GetRunningObjectTable(int reserved,out IRunningObjectTable table);
  [DllImport("ole32.dll",CharSet=CharSet.Unicode,PreserveSig=false)] public static extern void CreateItemMoniker(string delimiter,string item,out IMoniker moniker);
  public static int Register(string name,object value) {
   IRunningObjectTable table=null; IMoniker moniker=null;
   try {GetRunningObjectTable(0,out table);CreateItemMoniker("!",name,out moniker);return table.Register(1,value,moniker);}
   finally {if(moniker!=null)Marshal.ReleaseComObject(moniker);if(table!=null)Marshal.ReleaseComObject(table);}
  }
  public static void Revoke(int cookie) {
   IRunningObjectTable table=null;
   try {GetRunningObjectTable(0,out table);table.Revoke(cookie);} finally {if(table!=null)Marshal.ReleaseComObject(table);}
  }
  public static bool Same(object a,object b) {
   IntPtr first=Marshal.GetIUnknownForObject(a),second=Marshal.GetIUnknownForObject(b);
   try{return first==second;}finally{Marshal.Release(first);Marshal.Release(second);}
  }
 }
}
'@
$cookie=0
try {
 $targetPid=[Diagnostics.Process]::GetCurrentProcess().Id+1000000
 $marker=New-Object Gokworks.ProcessLookupTest.Marker
 $cookie=[Gokworks.ProcessLookupTest.Probe]::Register('SolidWorks_PID_'+$targetPid,$marker)
 $hostType=([System.Management.Automation.PSTypeName]$env:GOKWORKS_TEST_HOST_TYPE).Type
 $method=$hostType.GetMethod('ConnectRunningApplication',[type[]]@([string],[int]))
 $selected=$method.Invoke($null,[object[]]@('Gokworks.IntentionallyMissingApplication',$targetPid))
 if(-not [Gokworks.ProcessLookupTest.Probe]::Same($marker,$selected)){throw 'Wrong ROT object selected'}
 [Console]::WriteLine('GOKWORKS_EXACT_PROCESS_LOOKUP_OK')
} finally {
 if($cookie -ne 0){[Gokworks.ProcessLookupTest.Probe]::Revoke($cookie)}
}
'''
    result=subprocess.run([str(powershell),'-NoLogo','-NoProfile','-NonInteractive','-STA','-Command',script],
        input='',encoding='utf-8',errors='replace',capture_output=True,timeout=40,
        creationflags=subprocess.CREATE_NO_WINDOW,
        env={**os.environ,'GOKWORKS_TEST_INTEROP':str(library),'GOKWORKS_TEST_HOST_SOURCE':str(root/source),
             'GOKWORKS_TEST_HOST_TYPE':host})
    assert result.returncode==0,result.stdout+result.stderr
    assert 'GOKWORKS_EXACT_PROCESS_LOOKUP_OK' in result.stdout,result.stdout+result.stderr
