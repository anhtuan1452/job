#define MyAppName "AI Subtitle Translator"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "AI Subtitle Translator"
#define MyAppExeName "AISubtitleTranslator.exe"
#define SourceDir "..\dist\main.dist"

[Setup]
; GUID tạo bởi: https://www.guidgenerator.com/
AppId={{A3F2C1D4-7B8E-4F5A-9C0D-2E1F3A4B5C6D}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://github.com
AppSupportURL=https://github.com
AppUpdatesURL=https://github.com
DefaultDirName={autopf}\AISubtitleTranslator
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Không yêu cầu quyền admin — cài vào AppData nếu muốn
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=AISubtitleTranslator_Setup_{#MyAppVersion}
SetupIconFile=
#ifdef DEV_MODE
Compression=none
SolidCompression=no
#else
Compression=lzma2/ultra64
SolidCompression=yes
#endif

WizardStyle=modern
WizardResizable=yes
ArchitecturesInstallIn64BitMode=x64compatible
; Hiện tiến trình khi uninstall
UninstallDisplayName={#MyAppName} {#MyAppVersion}
UninstallDisplayIcon={app}\{#MyAppExeName}
; Thêm entry vào Add/Remove Programs
VersionInfoVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; Toàn bộ thư mục Nuitka standalone (bao gồm EXE + DLLs + .pyd + data)
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Ghi version vào registry để có thể đọc bằng script update hoặc các tool khác
Root: HKCU; Subkey: "Software\AISubtitleTranslator"; ValueType: string; ValueName: "Version"; ValueData: "{#MyAppVersion}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\AISubtitleTranslator"; ValueType: string; ValueName: "InstallPath"; ValueData: "{app}"; Flags: uninsdeletekey

[UninstallDelete]
; Xóa file log tạm nếu có
Type: filesandordirs; Name: "{app}\*.log"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[Code]
// Kiểm tra .NET Framework hoặc VC++ nếu cần trong tương lai
// Hiện tại Nuitka standalone đã bundle đủ runtime
procedure InitializeWizard;
begin
  // Placeholder cho future checks
end;