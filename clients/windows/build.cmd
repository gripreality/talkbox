@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "FX=%WINDIR%\Microsoft.NET\Framework\v4.0.30319"
set "REF=%FX%"
set "SDK=%ProgramFiles(x86)%\Reference Assemblies\Microsoft\Framework\.NETFramework\v4.8"
if exist "%SDK%\UIAutomationClient.dll" set "REF=%SDK%"
if not exist "%FX%\csc.exe" (
    echo Install the .NET Framework 4.8 compiler for Windows.
    popd
    exit /b 1
)
"%FX%\csc.exe" /nologo /target:winexe /platform:anycpu /optimize+ /out:LanReader.exe /win32icon:LanReader.ico ^
  /lib:"%REF%","%FX%\WPF" ^
  /reference:System.dll,System.Core.dll,System.Xml.dll,System.Drawing.dll,System.Windows.Forms.dll ^
  /reference:System.Security.dll,System.Net.Http.dll,System.Runtime.Serialization.dll ^
  /reference:UIAutomationClient.dll,UIAutomationTypes.dll,WindowsBase.dll ^
  Reader.cs LanReader.cs
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" echo If reference assemblies are missing, install the .NET Framework 4.8 Developer Pack.
popd
exit /b %RESULT%
