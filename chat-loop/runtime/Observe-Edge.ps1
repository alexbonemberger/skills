$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
try {
 Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
 Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public static class CL2Windows {
 delegate bool EnumProc(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr l);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);
 public static long[] Handles() { var r=new List<long>(); EnumWindows((h,l)=>{if(IsWindowVisible(h)){uint p;GetWindowThreadProcessId(h,out p);try{using(var x=System.Diagnostics.Process.GetProcessById((int)p)){if(x.ProcessName=="msedge")r.Add(h.ToInt64());}}catch(ArgumentException){} }return true;},IntPtr.Zero);return r.ToArray(); }
 public static uint Pid(long h){uint p;GetWindowThreadProcessId(new IntPtr(h),out p);return p;}
}
'@
 function OutsideDocument($e,$root){
   $walker=[System.Windows.Automation.TreeWalker]::RawViewWalker
   for($n=0;$n -lt 64;$n++){
     if([System.Windows.Automation.Automation]::Compare($e,$root)){return $true}
     if($e.Current.ControlType -eq [System.Windows.Automation.ControlType]::Document){return $false}
     $e=$walker.GetParent($e); if($null -eq $e){return $false}
   }
   return $false
 }
 function ReadWindow([long]$h){
   $root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$h)
   $cond=[System.Windows.Automation.OrCondition]::new([System.Windows.Automation.Condition[]]@(
       [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit),
       [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::ComboBox),
       [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::TabItem)))
   $items=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,$cond)
   $addresses=@(); $selected=@()
   foreach($e in $items){
     if(-not (OutsideDocument $e $root)){continue}
     $c=$e.Current
     if($c.ControlType -eq [System.Windows.Automation.ControlType]::TabItem){
       $p=$null; if($e.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern,[ref]$p) -and $p.Current.IsSelected){$selected+= ,($e.GetRuntimeId() -join '.')};continue
     }
     if(($c.AutomationId+' '+$c.Name+' '+$c.HelpText) -notmatch '(?i)address|omnibox|urlbar|endere[cç]'){continue}
     $p=$null; if(-not $e.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$p)){continue}
     $v=$p.Current.Value
     if($v -cmatch '^chatgpt\.com(?:/g/g-p-[0-9a-f]{32}(?:-[A-Za-z0-9][A-Za-z0-9_-]{0,127})?)?/c/[A-Za-z0-9_-]{1,128}\z'){$v='https://'+$v}
     if(-not [string]::IsNullOrWhiteSpace($v)){$addresses+= [ordered]@{url=$v;focused=$c.HasKeyboardFocus}}
   }
   $urls=@($addresses|ForEach-Object {$_.url}|Sort-Object -Unique -CaseSensitive)
   if($urls.Count -ne 1 -or $urls[0] -cnotmatch '^https://chatgpt\.com(?:/g/g-p-[0-9a-f]{32}(?:-[A-Za-z0-9][A-Za-z0-9_-]{0,127})?)?/c/[A-Za-z0-9_-]{1,128}\z' -or $selected.Count -ne 1 -or @($addresses|Where-Object {$_.focused}).Count -ne 0){return $null}
   [ordered]@{url=$urls[0];hwnd=$h;pid=[CL2Windows]::Pid($h);tab=$selected[0];addressUnfocused=$true;selectedCount=1}
 }
 # Only inspect explicitly visible windows, never activate/select a tab, never read page text.
 $rows=@(); $errors=0
 foreach($h in [CL2Windows]::Handles()){
   try{$a=ReadWindow $h; if($null -eq $a){continue}; Start-Sleep -Milliseconds 250; $b=ReadWindow $h; if($null -ne $b -and $a.url -ceq $b.url -and $a.pid -eq $b.pid -and $a.tab -ceq $b.tab){$rows+= $b}}catch{$errors++}
 }
 [ordered]@{status='OBSERVED';rows=$rows;windowErrors=$errors;dispatches=0}|ConvertTo-Json -Depth 6 -Compress
}catch{[ordered]@{status='PROBE_FAILED';reason=$_.Exception.GetType().FullName;message=$_.Exception.Message;dispatches=0}|ConvertTo-Json -Depth 4 -Compress}
