param([Parameter(Mandatory=$true)][long]$ExpectedHwnd,[Parameter(Mandatory=$true)][long]$ExpectedPid,[Parameter(Mandatory=$true)][string]$ExpectedTab,[Parameter(Mandatory=$true)][string]$EvidenceRoot,[Parameter(Mandatory=$true)][string]$Target)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$attempted=$false;$returned=$false;$draftAttempted=$false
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
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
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
 function ReadWindow([long]$h,[bool]$AllowFocused=$false){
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
     if($v -cmatch '^chatgpt\.com(?:/[A-Za-z0-9_-]+)*/?\z'){$v='https://'+$v}
     if(-not [string]::IsNullOrWhiteSpace($v)){$addresses+= [ordered]@{url=$v;focused=$c.HasKeyboardFocus}}
   }
   $urls=@($addresses|ForEach-Object {$_.url}|Sort-Object -Unique -CaseSensitive)
   if($urls.Count -ne 1 -or $urls[0] -cnotmatch '^https://chatgpt\.com(?:/[A-Za-z0-9_-]+)*/?\z' -or $selected.Count -ne 1 -or (-not $AllowFocused -and @($addresses|Where-Object {$_.focused}).Count -ne 0)){return $null}
   [ordered]@{url=$urls[0];hwnd=$h;pid=[CL2Windows]::Pid($h);tab=$selected[0];addressUnfocused=(@($addresses|Where-Object {$_.focused}).Count -eq 0);selectedCount=1}
 }

 if($Target -cnotmatch '^https://chatgpt\.com(?:/g/g-p-[0-9a-f]{32}(?:-[A-Za-z0-9][A-Za-z0-9_-]{0,127})?)?/c/[A-Za-z0-9_-]{1,128}\z'){throw 'INVALID_TARGET'}
 $request=[IO.File]::ReadAllText((Join-Path $EvidenceRoot 'request.json'))|ConvertFrom-Json
 $Nonce=[string]$request.nonce;$prompt=[string]$request.prompt;$ack=[string]$request.ack
 if($Nonce -cnotmatch '^[a-f0-9]{32}$' -or $ack -cne ('CL3_ACK_'+$Nonce) -or $prompt.Contains($ack) -or $request.target -cne $Target){throw 'INVALID_REQUEST'}
 function PutOnce([string]$name,$obj){
   $bytes=[Text.UTF8Encoding]::new($false).GetBytes(($obj|ConvertTo-Json -Depth 15 -Compress))
   $f=[IO.FileStream]::new((Join-Path $EvidenceRoot $name),[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
   try{$f.Write($bytes,0,$bytes.Length);$f.Flush($true)}finally{$f.Dispose()}
 }
 function Bound {
   $b=ReadWindow $ExpectedHwnd
   if($null -eq $b -or $b.pid -ne $ExpectedPid -or $b.tab -cne $ExpectedTab){throw 'BOUND_TAB_NOT_OBSERVED'}
   return $b
 }
 function TargetBound {
   $b=Bound
   if($b.url -cne $Target){throw 'TARGET_CHANGED'}
   return $b
 }
 function Foreground {if([CL2Windows]::GetForegroundWindow().ToInt64() -ne $ExpectedHwnd){throw 'EDGE_FOREGROUND_NOT_VERIFIED'}}
 function Elements {
   $root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$ExpectedHwnd)
   foreach($e in $root.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)){
     if(-not $e.Current.IsOffscreen -and -not (OutsideDocument $e $root)){$e}
   }
 }
 function Editor {
   $ed=@(Elements|Where-Object {$c=$_.Current;$c.ControlType -eq [System.Windows.Automation.ControlType]::Edit -and ($c.Name -match '^(?i:Pergunte ao ChatGPT|Ask anything|Mensagem para o ChatGPT|Message ChatGPT|Novo chat em .+|New chat in .+|Pergunte qualquer coisa)$' -or $c.AutomationId -match '(?i)prompt|composer|textarea')})
   if($ed.Count -ne 1){throw ('COMPOSER_NOT_UNIQUE_'+$ed.Count)}
   $e=$ed[0];$v=$null
   if(-not $e.Current.IsEnabled -or -not $e.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$v) -or $v.Current.IsReadOnly){throw 'COMPOSER_NOT_WRITABLE'}
   return $e
 }
 function Value($e){$v=$null;if(-not $e.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$v)){throw 'VALUE_UNSUPPORTED'};return $v.Current.Value}
 function SendButtons {
   foreach($e in Elements){$c=$e.Current;if($c.ControlType -ne [System.Windows.Automation.ControlType]::Button -or -not $c.IsEnabled){continue}
     if($c.Name -notmatch '^(?i:Enviar|Enviar mensagem|Enviar prompt|Send|Send message|Send prompt)$' -and $c.AutomationId -cne 'send-button'){continue}
     $v=$null;if($e.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$v)){$e}
   }
 }
 function Busy {
   foreach($e in Elements){$c=$e.Current;if($c.ControlType -ne [System.Windows.Automation.ControlType]::Button){continue};if($c.Name -match '^(?i:Parar|Parar de gerar|Parar geração|Interromper geração|Interromper|Stop|Stop generating|Stop streaming|Stop response)$' -or $c.AutomationId -match '(?i)^stop[-_]?button$'){return $true}}
   return $false
 }
 function ExactText([string]$text){
   foreach($el in Elements){$c=$el.Current;if($c.ControlType -eq [System.Windows.Automation.ControlType]::Text -and ([string]$c.Name).Trim() -ceq $text){return $true}}
   return $false
 }
 # Verify the target is unique among observable selected tabs.
 $matches=@();$windowErrors=0
 foreach($h in [CL2Windows]::Handles()){try{$x=ReadWindow $h;if($null -ne $x -and $x.url -ceq $Target){$matches+= $x}}catch{$windowErrors++}}
 if($windowErrors -ne 0 -or $matches.Count -ne 1 -or $matches[0].hwnd -ne $ExpectedHwnd){throw 'TARGET_NOT_UNIQUE'}
 $b=TargetBound;$e=Editor
 if((Busy) -or (ExactText $ack) -or (ExactText $prompt)){throw 'PREEXISTING_ACK_OR_BUSY'}
 Start-Sleep -Milliseconds 1500;$null=TargetBound;if(Busy){throw 'BUSY_BEFORE_DRAFT'}
 if(-not [string]::IsNullOrWhiteSpace((Value $e))){throw 'NONEMPTY_DRAFT'}
 PutOnce 'draft-intent.json' ([ordered]@{action='PREPARE_STEP_ONCE';nonce=$Nonce;target=$Target;prompt=$prompt;hwnd=$ExpectedHwnd;pid=$ExpectedPid;tab=$ExpectedTab;utc=[DateTime]::UtcNow.ToString('o')})
 $null=[CL2Windows]::SetForegroundWindow([IntPtr]$ExpectedHwnd);Start-Sleep -Milliseconds 250;Foreground;$null=TargetBound
 $e=Editor;if(-not [string]::IsNullOrWhiteSpace((Value $e))){throw 'DRAFT_CHANGED'}
 $e.SetFocus();Foreground;$null=TargetBound
 if(-not $e.Current.HasKeyboardFocus){throw 'EDITOR_FOCUS_NOT_VERIFIED'}
 $v=$null;if(-not $e.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$v)){throw 'VALUE_UNSUPPORTED'}
 $draftAttempted=$true;$v.SetValue($prompt)
 Start-Sleep -Milliseconds 500;Foreground;$null=TargetBound;$e=Editor
 if((Value $e) -cne $prompt){throw 'DRAFT_READBACK_MISMATCH'}
 $buttons=@(SendButtons);if($buttons.Count -ne 1){throw ('SEND_BUTTON_NOT_UNIQUE_'+$buttons.Count)}
 $sendId=$buttons[0].GetRuntimeId() -join '.'
 PutOnce 'send-intent.json' ([ordered]@{action='SEND_STEP_ONCE';nonce=$Nonce;target=$Target;prompt=$prompt;hwnd=$ExpectedHwnd;pid=$ExpectedPid;tab=$ExpectedTab;sendRuntimeId=$sendId;utc=[DateTime]::UtcNow.ToString('o')})
 Foreground;$null=TargetBound;if(Busy){throw 'BUSY_BEFORE_SEND'};$e=Editor;if((Value $e) -cne $prompt){throw 'DRAFT_CHANGED_BEFORE_SEND'}
 $buttons=@(SendButtons);if($buttons.Count -ne 1 -or ($buttons[0].GetRuntimeId() -join '.') -cne $sendId){throw 'SEND_CONTROL_DRIFT'}
 $v=$null;if(-not $buttons[0].TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$v)){throw 'SEND_INVOKE_UNSUPPORTED'}
 $attempted=$true;$v.Invoke();$returned=$true
 PutOnce 'send-returned.json' ([ordered]@{nonce=$Nonce;utc=[DateTime]::UtcNow.ToString('o');deliveryConfirmed=$false})
 $watch=[Diagnostics.Stopwatch]::StartNew();$last=$null;$count=0;$idleStart=-1.0;$ackSeen=$false;$promptSeen=$false;$busy=$true;$empty=$false;$routeChanged=$false
 while($watch.Elapsed.TotalSeconds -lt 105){
   Start-Sleep -Milliseconds 1000
   try{
     $b=Bound;$last=$b.url;if($last -cne $Target){$routeChanged=$true;break}
     $promptSeen=ExactText $prompt;$ackSeen=ExactText $ack;$busy=Busy;$empty=[string]::IsNullOrWhiteSpace((Value (Editor)))
     $after=TargetBound
     if($promptSeen -and $ackSeen -and -not $busy -and $empty){if($count -eq 0){$idleStart=$watch.Elapsed.TotalSeconds};$count++}else{$count=0;$idleStart=-1.0}
   }catch{$count=0;$idleStart=-1.0;continue}
   if($count -ge 3 -and ($watch.Elapsed.TotalSeconds-$idleStart) -ge 4){break}
 }
 $idleSeconds=if($idleStart -ge 0){$watch.Elapsed.TotalSeconds-$idleStart}else{0}
 $ok=$count -ge 3 -and $idleSeconds -ge 4 -and -not $routeChanged -and $promptSeen -and $ackSeen -and -not $busy -and $empty
 $r=[ordered]@{status=if($ok){'STEP_UI_ACK_IDLE_OBSERVED'}else{'STEP_RECONCILE'};nonce=$Nonce;url=$last;hwnd=$ExpectedHwnd;pid=$ExpectedPid;tab=$ExpectedTab;stableObservations=$count;idleSeconds=$idleSeconds;promptObserved=$promptSeen;ackObserved=$ackSeen;busyObserved=$busy;composerEmpty=$empty;foreignRouteObserved=$routeChanged;invocationAttempted=$attempted;invokeReturned=$returned;addressUnfocused=$ok;selectedCount=if($ok){1}else{0}}
 PutOnce 'step-observation.json' $r
 $r|ConvertTo-Json -Depth 10 -Compress
}catch{[ordered]@{status='PROBE_FAILED';reason=$_.Exception.GetType().FullName;message=$_.Exception.Message;line=$_.InvocationInfo.ScriptLineNumber;draftAttempted=$draftAttempted;invocationAttempted=$attempted;invokeReturned=$returned;next='RECONCILE_NO_AUTOMATIC_RETRY'}|ConvertTo-Json -Depth 5 -Compress}
