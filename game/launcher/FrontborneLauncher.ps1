# FrontborneLauncher.ps1
# Frontborne's own launcher: a sign-in window that talks to the Frontborne online service and
# starts Frontborne.exe already signed in with that account. The service URL is a field in the
# window (saved in %LOCALAPPDATA%\Frontborne\launcher.json; default from FRONTBORNE_SERVICE or
# http://127.0.0.1:8787/).
#
# The session token is kept in %LOCALAPPDATA%\Frontborne\session.json and passed to the game.
# When the service cannot be reached, the launcher falls back to local profiles
# (%LOCALAPPDATA%\Frontborne\accounts.json, PBKDF2 hash) and starts the game offline.
# Passwords are never stored as plain text.
#
# Works in Windows PowerShell 5.1 (WPF from .NET Framework 4.x). No extra install is needed.

$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName PresentationFramework
Add-Type -AssemblyName PresentationCore
Add-Type -AssemblyName WindowsBase

$script:GameRoot = Split-Path -Parent $PSScriptRoot
$script:BinDir = Join-Path $script:GameRoot 'bin'
$script:ExePath = Join-Path $script:BinDir 'Frontborne.exe'
$script:DataWeapon = Join-Path $script:BinDir 'data\weapon'
$script:DataDir = Join-Path $env:LOCALAPPDATA 'Frontborne'
$script:AccountsFile = Join-Path $script:DataDir 'accounts.json'
$script:SettingsFile = Join-Path $script:DataDir 'launcher.json'
$script:SessionFile = Join-Path $script:DataDir 'session.json'
$script:ServiceUrl = 'http://127.0.0.1:8787/'
$script:CreateMode = $false

function Brush([string]$Hex) {
    $converter = New-Object System.Windows.Media.BrushConverter
    return $converter.ConvertFromString($Hex)
}

$xaml = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Frontborne" Width="1000" Height="620" WindowStyle="None" AllowsTransparency="True"
        Background="Transparent" ResizeMode="NoResize" WindowStartupLocation="CenterScreen"
        FontFamily="Segoe UI" UseLayoutRounding="True">
  <Window.Resources>
    <Style x:Key="Field" TargetType="TextBox">
      <Setter Property="Background" Value="#0F1713"/>
      <Setter Property="Foreground" Value="#F2EAD8"/>
      <Setter Property="CaretBrush" Value="#E9C77A"/>
      <Setter Property="BorderBrush" Value="#2B3B31"/>
      <Setter Property="BorderThickness" Value="1"/>
      <Setter Property="Padding" Value="12,10"/>
      <Setter Property="FontSize" Value="15"/>
      <Setter Property="Height" Value="44"/>
    </Style>
    <Style x:Key="SecretField" TargetType="PasswordBox">
      <Setter Property="Background" Value="#0F1713"/>
      <Setter Property="Foreground" Value="#F2EAD8"/>
      <Setter Property="CaretBrush" Value="#E9C77A"/>
      <Setter Property="BorderBrush" Value="#2B3B31"/>
      <Setter Property="BorderThickness" Value="1"/>
      <Setter Property="Padding" Value="12,10"/>
      <Setter Property="FontSize" Value="15"/>
      <Setter Property="Height" Value="44"/>
    </Style>
    <Style x:Key="PrimaryButton" TargetType="Button">
      <Setter Property="Foreground" Value="#12140F"/>
      <Setter Property="Background" Value="#E0B466"/>
      <Setter Property="FontSize" Value="15"/>
      <Setter Property="FontWeight" Value="Bold"/>
      <Setter Property="Height" Value="46"/>
      <Setter Property="Cursor" Value="Hand"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="Button">
            <Border x:Name="Chrome" CornerRadius="8" Background="{TemplateBinding Background}" BorderBrush="#F0D49A" BorderThickness="1">
              <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="Chrome" Property="Background" Value="#F0CC86"/>
              </Trigger>
              <Trigger Property="IsPressed" Value="True">
                <Setter TargetName="Chrome" Property="Background" Value="#C79A50"/>
              </Trigger>
              <Trigger Property="IsEnabled" Value="False">
                <Setter TargetName="Chrome" Property="Opacity" Value="0.45"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style x:Key="GhostButton" TargetType="Button">
      <Setter Property="Foreground" Value="#D9D6C8"/>
      <Setter Property="Background" Value="#131C17"/>
      <Setter Property="FontSize" Value="14"/>
      <Setter Property="Height" Value="42"/>
      <Setter Property="Cursor" Value="Hand"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="Button">
            <Border x:Name="Chrome" CornerRadius="8" Background="{TemplateBinding Background}" BorderBrush="#33453A" BorderThickness="1">
              <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="Chrome" Property="Background" Value="#1F2C24"/>
                <Setter TargetName="Chrome" Property="BorderBrush" Value="#E0B466"/>
              </Trigger>
              <Trigger Property="IsPressed" Value="True">
                <Setter TargetName="Chrome" Property="Background" Value="#0D1410"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style x:Key="WindowButton" TargetType="Button">
      <Setter Property="Foreground" Value="#A9B3A9"/>
      <Setter Property="Background" Value="Transparent"/>
      <Setter Property="BorderThickness" Value="0"/>
      <Setter Property="Width" Value="34"/>
      <Setter Property="Height" Value="30"/>
      <Setter Property="FontSize" Value="15"/>
      <Setter Property="Cursor" Value="Hand"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="Button">
            <Border x:Name="Chrome" CornerRadius="6" Background="{TemplateBinding Background}">
              <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="Chrome" Property="Background" Value="#223027"/>
                <Setter Property="Foreground" Value="#F3E8CF"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
  </Window.Resources>

  <Border x:Name="Root" CornerRadius="18" Background="#0B100D" BorderBrush="#2E3C32" BorderThickness="1">
    <Grid>
      <Grid.ColumnDefinitions>
        <ColumnDefinition Width="1.04*"/>
        <ColumnDefinition Width="1*"/>
      </Grid.ColumnDefinitions>

      <!-- Left: brand panel -->
      <Border Grid.Column="0" CornerRadius="18,0,0,18">
        <Border.Background>
          <LinearGradientBrush StartPoint="0,0" EndPoint="1,1">
            <GradientStop Color="#223A2D" Offset="0"/>
            <GradientStop Color="#111C16" Offset="0.56"/>
            <GradientStop Color="#080C0A" Offset="1"/>
          </LinearGradientBrush>
        </Border.Background>
        <Grid Margin="46,40,42,34">
          <StackPanel VerticalAlignment="Top">
            <TextBlock Text="FRONTBORNE" FontFamily="Bahnschrift SemiBold, Segoe UI" FontSize="38" FontWeight="Bold" Foreground="#F0D49A"/>
            <TextBlock Text="TACTICAL FPS  /  FIRST BUILD" FontSize="11" FontWeight="SemiBold" Foreground="#C4B37D" Margin="2,2,0,0"/>
            <Rectangle Height="2" Fill="#D8AE61" HorizontalAlignment="Left" Width="74" Margin="2,26,0,0"/>
            <TextBlock Text="Your fight starts here." FontFamily="Bahnschrift SemiBold, Segoe UI" FontSize="28" Foreground="#F2EFE4" Margin="0,24,0,0" TextWrapping="Wrap"/>
            <TextBlock Text="Sign in with your Frontborne account. Friends, clans and the server list use the same service. No email." Foreground="#B6C0B5" FontSize="14" TextWrapping="Wrap" Margin="0,12,20,0" LineHeight="21"/>
          </StackPanel>
          <StackPanel VerticalAlignment="Bottom">
            <Border Background="#0B130F" BorderBrush="#2C3D32" BorderThickness="1" CornerRadius="10" Padding="16,12">
              <StackPanel>
                <TextBlock Text="FRONTBORNE ACCOUNT SERVICE" Foreground="#D9BE7E" FontSize="11" FontWeight="Bold"/>
                <TextBlock x:Name="TxtReady" Foreground="#D7DED5" FontSize="13" Margin="0,6,0,0" TextWrapping="Wrap"/>
                <TextBlock Text="If the service is not running, local profiles and guest mode still work offline." Foreground="#8FA093" FontSize="12" Margin="0,6,0,0" TextWrapping="Wrap"/>
              </StackPanel>
            </Border>
            <TextBlock Text="Session and local profiles: %LOCALAPPDATA%\Frontborne" Foreground="#74857A" FontSize="11" Margin="2,12,0,0"/>
          </StackPanel>
        </Grid>
      </Border>

      <!-- Right: sign-in card -->
      <Grid Grid.Column="1" Margin="42,26,42,32">
        <Grid.RowDefinitions>
          <RowDefinition Height="Auto"/>
          <RowDefinition Height="*"/>
        </Grid.RowDefinitions>
        <StackPanel Grid.Row="0" Orientation="Horizontal" HorizontalAlignment="Right">
          <Button x:Name="BtnMin" Style="{StaticResource WindowButton}" Content="-" ToolTip="Minimize"/>
          <Button x:Name="BtnClose" Style="{StaticResource WindowButton}" Content="X" ToolTip="Close" Margin="4,0,0,0"/>
        </StackPanel>

        <StackPanel Grid.Row="1" VerticalAlignment="Center">
          <TextBlock x:Name="TxtTitle" Text="Sign in to Frontborne" FontFamily="Bahnschrift SemiBold, Segoe UI" FontSize="27" Foreground="#F4F0E4"/>
          <TextBlock x:Name="TxtSubtitle" Text="Use your Frontborne account, or a local profile when offline." Foreground="#93A297" FontSize="13" Margin="0,6,0,14"/>

          <TextBlock Text="SERVICE URL" Foreground="#C8B98E" FontSize="11" FontWeight="Bold" Margin="0,0,0,4"/>
          <TextBox x:Name="TxtService" Style="{StaticResource Field}" Height="34" FontSize="13" Padding="10,6" MaxLength="180" ToolTip="Frontborne service address, for example http://127.0.0.1:8787/"/>

          <TextBlock Text="USERNAME" Foreground="#C8B98E" FontSize="11" FontWeight="Bold" Margin="0,10,0,4"/>
          <TextBox x:Name="TxtUser" Style="{StaticResource Field}" MaxLength="16" ToolTip="2 to 16 letters, digits or underscore"/>

          <TextBlock x:Name="PassLabel" Text="PASSWORD" Foreground="#C8B98E" FontSize="11" FontWeight="Bold" Margin="0,10,0,4"/>
          <PasswordBox x:Name="TxtPass" Style="{StaticResource SecretField}" MaxLength="128"/>

          <StackPanel x:Name="ConfirmPanel" Visibility="Collapsed" Margin="0,10,0,0">
            <TextBlock Text="PASSWORD AGAIN" Foreground="#C8B98E" FontSize="11" FontWeight="Bold" Margin="0,0,0,6"/>
            <PasswordBox x:Name="TxtConfirm" Style="{StaticResource SecretField}" MaxLength="128"/>
          </StackPanel>

          <StackPanel x:Name="ResetPanel" Visibility="Collapsed" Margin="0,4,0,0">
            <TextBlock Text="RESET CODE (FROM THE SERVICE HOST)" Foreground="#C8B98E" FontSize="11" FontWeight="Bold" Margin="0,4,0,4"/>
            <TextBox x:Name="TxtResetToken" Style="{StaticResource Field}" MaxLength="600" ToolTip="Run frontborne_service.py --reset-token USERNAME on the service PC, or ask the host for this code."/>
            <TextBlock Text="NEW PASSWORD" Foreground="#C8B98E" FontSize="11" FontWeight="Bold" Margin="0,8,0,4"/>
            <PasswordBox x:Name="TxtResetPass" Style="{StaticResource SecretField}" MaxLength="128"/>
            <TextBlock Text="NEW PASSWORD AGAIN" Foreground="#C8B98E" FontSize="11" FontWeight="Bold" Margin="0,8,0,4"/>
            <PasswordBox x:Name="TxtResetPass2" Style="{StaticResource SecretField}" MaxLength="128"/>
            <Button x:Name="BtnResetConfirm" Style="{StaticResource PrimaryButton}" Content="Set new password" Margin="0,8,0,0"/>
            <Button x:Name="BtnResetBack" Style="{StaticResource GhostButton}" Content="Back to sign in" Margin="0,8,0,0"/>
          </StackPanel>

          <TextBlock x:Name="TxtMessage" Foreground="#F08A76" FontSize="13" Margin="0,14,0,0" TextWrapping="Wrap" MinHeight="20"/>

          <Button x:Name="BtnPrimary" Style="{StaticResource PrimaryButton}" Content="Sign in and play" Margin="0,8,0,0" IsDefault="True"/>
          <Button x:Name="BtnSwitch" Style="{StaticResource GhostButton}" Content="Create an account" Margin="0,10,0,0"/>
          <Button x:Name="BtnForgot" Style="{StaticResource GhostButton}" Content="Forgot password? (reset code)" Margin="0,10,0,0" ToolTip="Ask the host for a reset code from frontborne_service.py --reset-token USERNAME"/>
          <Button x:Name="BtnDelete" Style="{StaticResource GhostButton}" Content="Delete account" Margin="0,10,0,0" ToolTip="Uses the username and password above; asks the service to delete that account"/>
          <Button x:Name="BtnGuest" Style="{StaticResource GhostButton}" Content="Continue as guest (Recruit, offline)" Margin="0,10,0,0" ToolTip="Skips accounts; starts the offline dev profile as Recruit"/>

          <TextBlock Text="Sign-in uses the service URL above. If it cannot be reached, a local profile still works offline." Foreground="#7C8C81" FontSize="11" TextWrapping="Wrap" Margin="2,12,0,0" LineHeight="16"/>
        </StackPanel>
      </Grid>
    </Grid>
  </Border>
</Window>
'@

try {
    [xml]$xml = $xaml
    $reader = New-Object System.Xml.XmlNodeReader $xml
    $script:Win = [Windows.Markup.XamlReader]::Load($reader)
} catch {
    [System.Windows.MessageBox]::Show("The Frontborne launcher window could not be created.`n`n" + $_.Exception.Message, "Frontborne Launcher", "OK", "Error") | Out-Null
    exit 1
}

function Get-Control([string]$Name) { return $script:Win.FindName($Name) }

function Show-Message([string]$Text, [string]$Colour) {
    $label = Get-Control 'TxtMessage'
    $label.Text = $Text
    $label.Foreground = Brush $Colour
}

function Set-CreateMode([bool]$Create) {
    $script:CreateMode = $Create
    $title = Get-Control 'TxtTitle'
    $subtitle = Get-Control 'TxtSubtitle'
    $confirm = Get-Control 'ConfirmPanel'
    $primary = Get-Control 'BtnPrimary'
    $switch = Get-Control 'BtnSwitch'
    if ($Create) {
        $title.Text = 'Create your Frontborne account'
        $subtitle.Text = 'Kept on the Frontborne service, or on this PC when it is offline.'
        $confirm.Visibility = [System.Windows.Visibility]::Visible
        $primary.Content = 'Create account and play'
        $switch.Content = 'I already have an account'
    } else {
        $title.Text = 'Sign in to Frontborne'
        $subtitle.Text = 'Use your Frontborne account, or a local profile when offline.'
        $confirm.Visibility = [System.Windows.Visibility]::Collapsed
        $primary.Content = 'Sign in and play'
        $switch.Content = 'Create an account'
    }
    Show-Message '' '#F08A76'
    (Get-Control 'TxtPass').Password = ''
    (Get-Control 'TxtConfirm').Password = ''
}

function Set-ResetMode([bool]$Reset) {
    $show = [System.Windows.Visibility]::Visible
    $hide = [System.Windows.Visibility]::Collapsed
    $title = Get-Control 'TxtTitle'
    $subtitle = Get-Control 'TxtSubtitle'
    if ($Reset) {
        $title.Text = 'Reset your Frontborne password'
        $subtitle.Text = 'Enter your username, the reset code from the service host, and a new password.'
    } else {
        $title.Text = if ($script:CreateMode) { 'Create your Frontborne account' } else { 'Sign in to Frontborne' }
        $subtitle.Text = if ($script:CreateMode) { 'Kept on the Frontborne service, or on this PC when it is offline.' } else { 'Use your Frontborne account, or a local profile when offline.' }
    }
    (Get-Control 'ResetPanel').Visibility = if ($Reset) { $show } else { $hide }
    (Get-Control 'BtnResetConfirm').Visibility = if ($Reset) { $show } else { $hide }
    (Get-Control 'BtnResetBack').Visibility = if ($Reset) { $show } else { $hide }
    (Get-Control 'PassLabel').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'TxtPass').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'ConfirmPanel').Visibility = if ($Reset -or -not $script:CreateMode) { $hide } else { $show }
    (Get-Control 'BtnPrimary').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'BtnSwitch').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'BtnForgot').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'BtnDelete').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'BtnGuest').Visibility = if ($Reset) { $hide } else { $show }
    if (-not $Reset) {
        (Get-Control 'TxtResetToken').Text = ''
        (Get-Control 'TxtResetPass').Password = ''
        (Get-Control 'TxtResetPass2').Password = ''
    }
    Show-Message '' '#F08A76'
}

function Read-Accounts {
    if (-not (Test-Path -LiteralPath $script:AccountsFile)) { return @() }
    $raw = Get-Content -LiteralPath $script:AccountsFile -Raw -Encoding UTF8
    if ([string]::IsNullOrWhiteSpace($raw)) { return @() }
    $data = $raw | ConvertFrom-Json
    if ($null -eq $data -or $null -eq $data.accounts) { return @() }
    return @($data.accounts)
}

function Save-Accounts($Accounts) {
    if (-not (Test-Path -LiteralPath $script:DataDir)) {
        New-Item -ItemType Directory -Path $script:DataDir -Force | Out-Null
    }
    $payload = [pscustomobject]@{ version = 1; accounts = @($Accounts) }
    $json = $payload | ConvertTo-Json -Depth 6
    Set-Content -LiteralPath $script:AccountsFile -Value $json -Encoding UTF8
}

function Normalize-ServiceUrl([string]$Text) {
    $u = ([string]$Text).Trim()
    if (-not $u) { return '' }
    if ($u -notmatch '^https?://[^\s"'']+$') { return '' }
    if (-not $u.EndsWith('/')) { $u += '/' }
    return $u
}

function Read-LauncherSettings {
    if (-not (Test-Path -LiteralPath $script:SettingsFile)) { return }
    try {
        $raw = Get-Content -LiteralPath $script:SettingsFile -Raw -Encoding UTF8
        if ([string]::IsNullOrWhiteSpace($raw)) { return }
        $data = $raw | ConvertFrom-Json
        if ($null -ne $data -and $data.serviceUrl) {
            $u = Normalize-ServiceUrl ([string]$data.serviceUrl)
            if ($u) { $script:ServiceUrl = $u }
        }
    } catch { }
}

function Save-LauncherSettings([string]$ServiceUrl) {
    try {
        if (-not (Test-Path -LiteralPath $script:DataDir)) {
            New-Item -ItemType Directory -Path $script:DataDir -Force | Out-Null
        }
        $payload = [pscustomobject]@{ version = 1; serviceUrl = $ServiceUrl }
        Set-Content -LiteralPath $script:SettingsFile -Value ($payload | ConvertTo-Json -Depth 4) -Encoding UTF8
    } catch { }
}

function Save-Session([string]$ServiceUrl, [string]$User, [string]$Token) {
    try {
        if (-not (Test-Path -LiteralPath $script:DataDir)) {
            New-Item -ItemType Directory -Path $script:DataDir -Force | Out-Null
        }
        $payload = [pscustomobject]@{
            version = 1
            serviceUrl = $ServiceUrl
            username = $User
            token = $Token
            saved = (Get-Date).ToString('o')
        }
        Set-Content -LiteralPath $script:SessionFile -Value ($payload | ConvertTo-Json -Depth 4) -Encoding UTF8
    } catch { }
}

function Invoke-ServiceJson([string]$Base, [string]$Path, $Body, [string]$Token = '') {
    try {
        $json = ConvertTo-Json -InputObject $Body -Compress
        $req = @{ Method = 'Post'; Uri = ($Base + $Path); ContentType = 'application/json'; Body = $json; TimeoutSec = 4; UseBasicParsing = $true; ErrorAction = 'Stop' }
        if ($Token) { $req.Headers = @{ Authorization = ('Bearer ' + $Token) } }
        $data = Invoke-RestMethod @req
        return @{ ok = $true; status = 200; data = $data; error = ''; network = $false }
    } catch {
        $resp = $_.Exception.Response
        if ($null -eq $resp) {
            return @{ ok = $false; status = 0; data = $null; error = ('Cannot reach the Frontborne service at ' + $Base); network = $true }
        }
        $status = 0
        try { $status = [int]$resp.StatusCode } catch { }
        $msg = ''
        try {
            $reader = New-Object System.IO.StreamReader($resp.GetResponseStream())
            $text = $reader.ReadToEnd()
            $reader.Dispose()
            $parsed = $text | ConvertFrom-Json
            if ($null -ne $parsed -and $parsed.error) { $msg = [string]$parsed.error }
        } catch { }
        if (-not $msg) { $msg = 'The Frontborne service refused that (HTTP ' + $status + ').' }
        return @{ ok = $false; status = $status; data = $null; error = $msg; network = $false }
    }
}

function Start-LocalAccount([string]$User, [string]$Pass, [string]$Confirm, [bool]$Create) {
    try {
        $accounts = @(Read-Accounts)
    } catch {
        Show-Message 'The local accounts file could not be read. Move %LOCALAPPDATA%\Frontborne\accounts.json aside and try again.' '#F08A76'
        return
    }
    $existing = $accounts | Where-Object { $_.username -ieq $User } | Select-Object -First 1
    if ($Create) {
        if ($existing) {
            Show-Message 'The service is unreachable and that local profile already exists on this PC. Sign in instead.' '#F08A76'
            return
        }
        if ($Pass -ne $Confirm) {
            Show-Message 'The two passwords are not the same.' '#F08A76'
            return
        }
        try {
            $salt = New-Salt
            $hash = Get-PasswordHash $Pass $salt
            $entry = [pscustomobject]@{
                username = $User
                salt = [Convert]::ToBase64String($salt)
                hash = [Convert]::ToBase64String($hash)
                created = (Get-Date).ToString('o')
            }
            $accounts = @($accounts) + $entry
            Save-Accounts $accounts
        } catch {
            Show-Message ('Could not save the local profile: ' + $_.Exception.Message) '#F08A76'
            return
        }
        Start-Game $User '' ''
    } else {
        if (-not $existing -or -not $existing.salt -or -not $existing.hash) {
            Show-Message ('Cannot reach the Frontborne service, and no local profile with that name exists on this PC. Check the service URL, or continue as guest.') '#F08A76'
            return
        }
        try {
            $salt = [Convert]::FromBase64String([string]$existing.salt)
            $expected = [Convert]::FromBase64String([string]$existing.hash)
            $actual = Get-PasswordHash $Pass $salt
        } catch {
            Show-Message 'The saved local profile is damaged. Create a new profile with another name.' '#F08A76'
            return
        }
        if (-not (Test-SameBytes $actual $expected)) {
            Show-Message 'Wrong password for that local profile.' '#F08A76'
            return
        }
        Start-Game $User '' ''
    }
}

function New-Salt {
    $bytes = New-Object byte[] 16
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return $bytes
}

function Get-PasswordHash([string]$Password, [byte[]]$Salt) {
    # PBKDF2 with 100,000 rounds. .NET Framework's constructor uses SHA-1; this is a local dev
    # profile lock, not a server credential. The real account service will replace it.
    $kdf = New-Object System.Security.Cryptography.Rfc2898DeriveBytes($Password, $Salt, 100000)
    try { return $kdf.GetBytes(32) } finally { $kdf.Dispose() }
}

function Test-SameBytes([byte[]]$A, [byte[]]$B) {
    if ($null -eq $A -or $null -eq $B -or $A.Length -ne $B.Length) { return $false }
    $diff = 0
    for ($i = 0; $i -lt $A.Length; $i++) { $diff = $diff -bor ($A[$i] -bxor $B[$i]) }
    return ($diff -eq 0)
}

function Start-Game([string]$ProfileName, [string]$ServiceUrl, [string]$Token) {
    if (-not (Test-Path -LiteralPath $script:ExePath)) {
        Show-Message 'Frontborne.exe is not built yet. Close this window and double-click "Build Frontborne.cmd" first.' '#F08A76'
        return
    }
    if (-not (Test-Path -LiteralPath $script:DataWeapon)) {
        Show-Message 'The Soldier Front game data is not in bin\data yet. Run "Build Frontborne.cmd" (or the play kit once), then try again.' '#F08A76'
        return
    }
    try {
        # Online: pass the service URL and session token so the game signs in with our service.
        # Offline fallback: --offline tells Frontborne.exe to use the local dev profile only.
        $arguments = ''
        if ($ServiceUrl -and $Token) {
            $arguments = '--service "' + $ServiceUrl + '" --profile "' + $ProfileName + '" --token "' + $Token + '"'
        } else {
            $arguments = '--offline --profile "' + $ProfileName + '"'
        }
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $script:ExePath
        $psi.WorkingDirectory = $script:BinDir
        $psi.Arguments = $arguments
        $psi.UseShellExecute = $true
        [System.Diagnostics.Process]::Start($psi) | Out-Null
        $script:Win.Close()
    } catch {
        Show-Message ('Could not start Frontborne.exe: ' + $_.Exception.Message) '#F08A76'
    }
}

$btnClose = Get-Control 'BtnClose'
$btnClose.Add_Click({ $script:Win.Close() })
$btnMin = Get-Control 'BtnMin'
$btnMin.Add_Click({ $script:Win.WindowState = [System.Windows.WindowState]::Minimized })

$root = Get-Control 'Root'
$root.Add_MouseLeftButtonDown({
    param($sender, $e)
    try { $script:Win.DragMove() } catch { }
})

$btnSwitch = Get-Control 'BtnSwitch'
$btnSwitch.Add_Click({ Set-CreateMode (-not $script:CreateMode) })

$btnGuest = Get-Control 'BtnGuest'
$btnGuest.Add_Click({ Start-Game 'Recruit' '' '' })

$btnForgot = Get-Control 'BtnForgot'
$btnForgot.Add_Click({ Set-ResetMode $true })

$btnResetBack = Get-Control 'BtnResetBack'
$btnResetBack.Add_Click({ Set-ResetMode $false })

$btnResetConfirm = Get-Control 'BtnResetConfirm'
$btnResetConfirm.Add_Click({
    $user = (Get-Control 'TxtUser').Text.Trim()
    $token = (Get-Control 'TxtResetToken').Text.Trim()
    $pass = (Get-Control 'TxtResetPass').Password
    $pass2 = (Get-Control 'TxtResetPass2').Password
    $serviceText = Normalize-ServiceUrl ((Get-Control 'TxtService').Text)
    if (-not $serviceText) { Show-Message 'Service URL must start with http:// or https:// and have no spaces or quotes.' '#F08A76'; return }
    if ($user -notmatch '^[A-Za-z0-9_]{2,16}$') { Show-Message 'Username must be 2 to 16 letters, digits or underscore.' '#F08A76'; return }
    if (-not $token) { Show-Message 'Enter the reset code from the service host.' '#F08A76'; return }
    if ($pass.Length -lt 6) { Show-Message 'Password must be at least 6 characters.' '#F08A76'; return }
    if ($pass -ne $pass2) { Show-Message 'The two passwords are not the same.' '#F08A76'; return }
    (Get-Control 'TxtService').Text = $serviceText
    Save-LauncherSettings $serviceText
    Show-Message 'Contacting the Frontborne service...' '#C8B98E'
    $result = Invoke-ServiceJson $serviceText '/v1/account/reset/confirm' @{ username = $user; token = $token; new_password = $pass }
    if ($result.ok) {
        Set-ResetMode $false
        (Get-Control 'TxtPass').Password = $pass
        Show-Message 'Password changed. Sign in with the new password.' '#8FE08A'
    } else {
        Show-Message $result.error '#F08A76'
    }
})

$btnDelete = Get-Control 'BtnDelete'
$btnDelete.Add_Click({
    $user = (Get-Control 'TxtUser').Text.Trim()
    $pass = (Get-Control 'TxtPass').Password
    $serviceText = Normalize-ServiceUrl ((Get-Control 'TxtService').Text)
    if (-not $serviceText) { Show-Message 'Service URL must start with http:// or https:// and have no spaces or quotes.' '#F08A76'; return }
    if ($user -notmatch '^[A-Za-z0-9_]{2,16}$') { Show-Message 'Username must be 2 to 16 letters, digits or underscore.' '#F08A76'; return }
    if ($pass.Length -lt 6) { Show-Message 'Type the account password above to delete the account.' '#F08A76'; return }
    (Get-Control 'TxtService').Text = $serviceText
    Save-LauncherSettings $serviceText
    Show-Message 'Checking the account before deletion...' '#C8B98E'
    $signin = Invoke-ServiceJson $serviceText '/v1/session' @{ username = $user; password = $pass; platform = 'launcher' }
    if (-not $signin.ok) { Show-Message $signin.error '#F08A76'; return }
    $token = ''
    try { $token = [string]$signin.data.token } catch { }
    if (-not $token) { Show-Message 'The service answered without a session token. Try again.' '#F08A76'; return }
    $result = Invoke-ServiceJson $serviceText '/v1/account/delete' @{ password = $pass } $token
    if ($result.ok) {
        Show-Message 'Account deleted on the Frontborne service. You can create a new account now.' '#8FE08A'
        (Get-Control 'TxtPass').Password = ''
    } else {
        Show-Message $result.error '#F08A76'
    }
})

$btnPrimary = Get-Control 'BtnPrimary'
$btnPrimary.Add_Click({
    $user = (Get-Control 'TxtUser').Text.Trim()
    $pass = (Get-Control 'TxtPass').Password
    $confirm = (Get-Control 'TxtConfirm').Password
    $serviceText = Normalize-ServiceUrl ((Get-Control 'TxtService').Text)
    if (-not $serviceText) {
        Show-Message 'Service URL must start with http:// or https:// and have no spaces or quotes.' '#F08A76'
        return
    }
    if ($user -notmatch '^[A-Za-z0-9_]{2,16}$') {
        Show-Message 'Username must be 2 to 16 letters, digits or underscore.' '#F08A76'
        return
    }
    if ($pass.Length -lt 6) {
        Show-Message 'Password must be at least 6 characters.' '#F08A76'
        return
    }
    if ($script:CreateMode -and $pass -ne $confirm) {
        Show-Message 'The two passwords are not the same.' '#F08A76'
        return
    }
    (Get-Control 'TxtService').Text = $serviceText
    Save-LauncherSettings $serviceText
    Show-Message 'Contacting the Frontborne service...' '#C8B98E'
    $path = '/v1/account/create'
    if (-not $script:CreateMode) { $path = '/v1/session' }
    $body = @{ username = $user; password = $pass; platform = 'launcher' }
    $result = Invoke-ServiceJson $serviceText $path $body
    if ($result.ok) {
        $token = ''
        try { $token = [string]$result.data.token } catch { }
        if ($token -and $token -match '^[A-Za-z0-9_\-\.]+$') {
            Save-Session $serviceText $user $token
            Start-Game $user $serviceText $token
            return
        }
        Show-Message 'The service answered without a session token. Try again.' '#F08A76'
        return
    }
    if (-not $result.network) {
        Show-Message $result.error '#F08A76'
        return
    }
    # Service unreachable: keep the local profile / guest path working offline.
    Start-LocalAccount $user $pass $confirm $script:CreateMode
})

# Service URL: environment first, then the saved launcher setting, then the local default.
if ($env:FRONTBORNE_SERVICE) {
    $envUrl = Normalize-ServiceUrl $env:FRONTBORNE_SERVICE
    if ($envUrl) { $script:ServiceUrl = $envUrl }
} else {
    Read-LauncherSettings
}
(Get-Control 'TxtService').Text = $script:ServiceUrl

# Ready status on the brand panel.
$ready = Get-Control 'TxtReady'
if (Test-Path -LiteralPath $script:ExePath) {
    if (Test-Path -LiteralPath $script:DataWeapon) {
        $ready.Text = 'Frontborne.exe is built and the game data is ready.'
    } else {
        $ready.Text = 'Frontborne.exe is built. Game data is missing: run Build Frontborne.cmd.'
    }
} else {
    $ready.Text = 'Not built yet. Close this window and double-click "Build Frontborne.cmd" in the game folder.'
}

$script:Win.ShowDialog() | Out-Null
