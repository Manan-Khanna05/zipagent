; ZipAgent-x64-setup.exe, built with Inno Setup 6 from a folder holding the
; files of the CLI release zip plus zipagent-gui.exe (see build-setup.ps1):
;
;   iscc /DPayload=C:\path\to\payload /DAppVersion=0.1.0 packaging\windows\zipagent.iss
;
; It installs for the current user only and needs no administrator rights.
; It uses the same folder as install.ps1 and puts it on PATH the same way,
; so either one updates what the other installed.

#ifndef Payload
  #define Payload "..\..\dist\payload"
#endif
#ifndef AppVersion
  #define AppVersion GetStringFileInfo(Payload + "\zipagent-gui.exe", "ProductVersion")
#endif
; The four numbers of the exe's version resource, such as 0.1.0.0. AppVersion
; can carry a suffix like -beta.1, which a version resource can't.
#ifndef NumVersion
  #define NumVersion GetVersionNumbersString(Payload + "\zipagent-gui.exe")
#endif

[Setup]
; Never change: Windows finds the installed copy to update or remove by it.
AppId=io.github.manankhanna.zipagent
AppName=ZipAgent
AppVersion={#AppVersion}
AppVerName=ZipAgent {#AppVersion}
AppPublisher=Manan
AppPublisherURL=https://github.com/Manan-Khanna05/zipagent
AppSupportURL=https://github.com/Manan-Khanna05/zipagent/issues
AppUpdatesURL=https://github.com/Manan-Khanna05/zipagent/releases
AppComments=Extract huge archives in place
AppCopyright=Copyright (c) 2026 Manan
; The setup's own version resource, which Windows shows under Properties >
; Details and which antivirus engines read. Without these, Inno Setup fills
; in only part of it.
VersionInfoVersion={#NumVersion}
VersionInfoTextVersion={#AppVersion}
VersionInfoProductVersion={#NumVersion}
VersionInfoProductTextVersion={#AppVersion}
VersionInfoCompany=Manan
VersionInfoDescription=ZipAgent Setup
VersionInfoProductName=ZipAgent
VersionInfoCopyright=Copyright (c) 2026 Manan
DefaultDirName={localappdata}\Programs\ZipAgent
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
UsedUserAreasWarning=no
; ARM64 Windows runs the x64 build through its built-in emulation.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\..\dist
OutputBaseFilename=ZipAgent-x64-setup
SetupIconFile=..\..\assets\icon\zipagent.ico
WizardStyle=modern
UninstallDisplayIcon={app}\zipagent-gui.exe
UninstallDisplayName=ZipAgent
#ifdef SignedUninstallerDir
; The uninstaller, and the copies of itself Setup runs from TEMP, carry the
; signature of the file of that name in this folder. Without one, the
; compiler writes it there unsigned and stops; it is signed and the setup
; compiled again (build-setup.ps1 -Prepare).
SignedUninstaller=yes
SignedUninstallerDir={#SignedUninstallerDir}
#endif
Compression=lzma2/max
SolidCompression=yes
; Tells Explorer and new terminals that PATH changed, on install and on
; uninstall.
ChangesEnvironment=yes
; Also lets Explorer pick up the "Open with" entries without a sign-out.
ChangesAssociations=yes

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; The short name for the CLI. A copy, since Windows has no symlinks without
; developer mode; it's a few MB.
Source: "{#Payload}\zipagent.exe"; DestDir: "{app}"; DestName: "za.exe"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\ZipAgent"; Filename: "{app}\zipagent-gui.exe"; WorkingDir: "{userdocs}"; Comment: "Extract huge archives in place"

[Registry]
; "Open with" for each archive type, without taking over the default app.
Root: HKCU; Subkey: "Software\Classes\ZipAgent.Archive"; ValueType: string; ValueData: "Archive"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\ZipAgent.Archive\DefaultIcon"; ValueType: string; ValueData: """{app}\zipagent-gui.exe"",0"
Root: HKCU; Subkey: "Software\Classes\ZipAgent.Archive\shell\open\command"; ValueType: string; ValueData: """{app}\zipagent-gui.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\Applications\zipagent-gui.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "ZipAgent"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\.zip\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.7z\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.tar\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.tgz\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.gz\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.tbz2\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.tbz\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.bz2\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.txz\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.xz\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.001\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.rar\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.r00\OpenWithProgids"; ValueType: string; ValueName: "ZipAgent.Archive"; ValueData: ""; Flags: uninsdeletevalue

[Run]
; The right-click menu lives in the user's registry hive and is written by
; the app itself, so the installer and the app's settings switch agree.
Filename: "{app}\zipagent-gui.exe"; Parameters: "--register-shell"; StatusMsg: "Adding ZipAgent to the right-click menu..."; Flags: runhidden waituntilterminated
Filename: "{app}\zipagent-gui.exe"; Description: "Open ZipAgent"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\zipagent-gui.exe"; Parameters: "--unregister-shell"; RunOnceId: "UnregisterShell"; Flags: runhidden waituntilterminated

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
const
  EnvKey = 'Environment';
  { The UpgradeCode in zipagent.wxs. }
  MsiUpgradeCode = '{083ECD39-645A-4455-AC0F-1647AC24D57A}';

{ True if ZipAgent-x64.msi is installed. It installs to the same folder, so
  the two must not be installed over each other; the MSI refuses the other
  way round. A per-user MSI has no key under HKCU\...\Uninstall, so this asks
  Windows Installer for products with the MSI's UpgradeCode. }
function MsiInstalled: Boolean;
var
  Installer, Products: Variant;
begin
  Result := False;
  try
    Installer := CreateOleObject('WindowsInstaller.Installer');
    Products := Installer.RelatedProducts(MsiUpgradeCode);
    Result := Products.Count > 0;
  except
    Log('Could not ask Windows Installer for ZipAgent-x64.msi: ' + GetExceptionMessage);
  end;
end;

function InitializeSetup: Boolean;
begin
  Result := not MsiInstalled;
  if not Result then
    SuppressibleMsgBox('ZipAgent is already installed by ZipAgent-x64.msi. Uninstall it under Settings, Apps, then run this setup again.',
      mbError, MB_OK, IDOK);
end;

{ True if Dir is one of the entries of the user's PATH, ignoring case. }
function PathHas(Path, Dir: String): Boolean;
begin
  Result := Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Path) + ';') > 0;
end;

procedure AddToPath(Dir: String);
var
  Path: String;
begin
  if not RegQueryStringValue(HKCU, EnvKey, 'Path', Path) then
    Path := '';
  if PathHas(Path, Dir) then
    exit;
  if (Path <> '') and (Path[Length(Path)] <> ';') then
    Path := Path + ';';
  { Expandable, like the value Windows creates, so entries such as
    %USERPROFILE%\bin keep working. }
  RegWriteExpandStringValue(HKCU, EnvKey, 'Path', Path + Dir);
end;

procedure RemoveFromPath(Dir: String);
var
  Path: String;
  P: Integer;
begin
  if not RegQueryStringValue(HKCU, EnvKey, 'Path', Path) then
    exit;
  Path := ';' + Path + ';';
  P := Pos(';' + Uppercase(Dir) + ';', Uppercase(Path));
  if P = 0 then
    exit;
  Delete(Path, P, Length(Dir) + 1);
  RegWriteExpandStringValue(HKCU, EnvKey, 'Path', Copy(Path, 2, Length(Path) - 2));
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    AddToPath(ExpandConstant('{app}'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveFromPath(ExpandConstant('{app}'));
end;
