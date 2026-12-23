# FrontborneLauncher.ps1
# Clean sign-in launcher for Frontborne. Signs in to the Frontborne service (or a local offline
# profile), then starts Frontborne.exe already signed in. Service URL is saved in
# %LOCALAPPDATA%\Frontborne\launcher.json. Session token is kept in session.json.
# Passwords are never stored as plain text. Windows PowerShell 5.1 compatible (WPF).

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
$script:SavedSession = $null

function Brush([string]$Hex) {
    $converter = New-Object System.Windows.Media.BrushConverter
    return $converter.ConvertFromString($Hex)
}

$xaml = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Frontborne" Width="940" Height="560" WindowStyle="None" AllowsTransparency="True"
        Background="Transparent" ResizeMode="NoResize" WindowStartupLocation="CenterScreen"
        FontFamily="Segoe UI" UseLayoutRounding="True">
  <Window.Resources>
    <Style x:Key="Field" TargetType="TextBox">
      <Setter Property="Background" Value="#111814"/>
      <Setter Property="Foreground" Value="#F4EFE2"/>
      <Setter Property="CaretBrush" Value="#E8C47A"/>
      <Setter Property="BorderBrush" Value="#27352D"/>
      <Setter Property="BorderThickness" Value="1"/>
      <Setter Property="Padding" Value="14,10"/>
      <Setter Property="FontSize" Value="15"/>
      <Setter Property="Height" Value="46"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="TextBox">
            <Border x:Name="Chrome" CornerRadius="8" Background="{TemplateBinding Background}" BorderBrush="{TemplateBinding BorderBrush}" BorderThickness="1">
              <ScrollViewer x:Name="PART_ContentHost" Margin="12,0" VerticalAlignment="Center"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsKeyboardFocused" Value="True">
                <Setter TargetName="Chrome" Property="BorderBrush" Value="#D8B06A"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style x:Key="SecretField" TargetType="PasswordBox">
      <Setter Property="Background" Value="#111814"/>
      <Setter Property="Foreground" Value="#F4EFE2"/>
      <Setter Property="CaretBrush" Value="#E8C47A"/>
      <Setter Property="BorderBrush" Value="#27352D"/>
      <Setter Property="BorderThickness" Value="1"/>
      <Setter Property="Padding" Value="14,10"/>
      <Setter Property="FontSize" Value="15"/>
      <Setter Property="Height" Value="46"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="PasswordBox">
            <Border x:Name="Chrome" CornerRadius="8" Background="{TemplateBinding Background}" BorderBrush="{TemplateBinding BorderBrush}" BorderThickness="1">
              <ScrollViewer x:Name="PART_ContentHost" Margin="12,0" VerticalAlignment="Center"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsKeyboardFocused" Value="True">
                <Setter TargetName="Chrome" Property="BorderBrush" Value="#D8B06A"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style x:Key="PrimaryButton" TargetType="Button">
      <Setter Property="Foreground" Value="#0B0E0B"/>
      <Setter Property="Background" Value="#E2B86C"/>
      <Setter Property="FontSize" Value="16"/>
      <Setter Property="FontWeight" Value="Bold"/>
      <Setter Property="Height" Value="50"/>
      <Setter Property="Cursor" Value="Hand"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="Button">
            <Border x:Name="Chrome" CornerRadius="9" Background="{TemplateBinding Background}">
              <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="Chrome" Property="Background" Value="#F0CE8A"/>
              </Trigger>
              <Trigger Property="IsPressed" Value="True">
                <Setter TargetName="Chrome" Property="Background" Value="#C69C54"/>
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
      <Setter Property="Foreground" Value="#DCE2DA"/>
      <Setter Property="Background" Value="#141D17"/>
      <Setter Property="FontSize" Value="14"/>
      <Setter Property="Height" Value="44"/>
      <Setter Property="Cursor" Value="Hand"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="Button">
            <Border x:Name="Chrome" CornerRadius="9" Background="{TemplateBinding Background}" BorderBrush="#2A3A30" BorderThickness="1">
              <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="Chrome" Property="Background" Value="#1C2821"/>
                <Setter TargetName="Chrome" Property="BorderBrush" Value="#D8B06A"/>
              </Trigger>
              <Trigger Property="IsPressed" Value="True">
                <Setter TargetName="Chrome" Property="Background" Value="#0F1712"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style x:Key="LinkButton" TargetType="Button">
      <Setter Property="Foreground" Value="#B9C4BA"/>
      <Setter Property="Background" Value="Transparent"/>
      <Setter Property="FontSize" Value="13"/>
      <Setter Property="Height" Value="30"/>
      <Setter Property="Cursor" Value="Hand"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="Button">
            <Border Background="Transparent">
              <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter Property="Foreground" Value="#F0D49A"/>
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
      <Setter Property="Width" Value="36"/>
      <Setter Property="Height" Value="32"/>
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

  <Border x:Name="Root" CornerRadius="20" Background="#0A0F0C" BorderBrush="#243129" BorderThickness="1">
    <Grid>
      <Grid.ColumnDefinitions>
        <ColumnDefinition Width="0.92*"/>
        <ColumnDefinition Width="1.08*"/>
      </Grid.ColumnDefinitions>

      <!-- Brand panel -->
      <Border Grid.Column="0" CornerRadius="20,0,0,20" ClipToBounds="True">
        <Border.Background>
          <LinearGradientBrush StartPoint="0,0" EndPoint="1,1">
            <GradientStop Color="#22382C" Offset="0"/>
            <GradientStop Color="#101A15" Offset="0.6"/>
            <GradientStop Color="#070B09" Offset="1"/>
          </LinearGradientBrush>
        </Border.Background>
        <Grid Margin="44,40,36,36">
          <StackPanel VerticalAlignment="Center">
            <Border Width="54" Height="4" Background="#D8AE61" HorizontalAlignment="Left" CornerRadius="2"/>
            <TextBlock Text="FRONTBORNE" FontFamily="Bahnschrift SemiBold, Segoe UI" FontSize="46" FontWeight="Bold" Foreground="#F2D79E" Margin="0,20,0,0"/>
            <TextBlock Text="Tactical shooter" FontSize="15" Foreground="#9FB0A3" Margin="3,6,0,0"/>
          </StackPanel>
          <TextBlock Text="Play free. Drop in. Win." FontSize="13" Foreground="#738478" VerticalAlignment="Bottom" Margin="3,0,0,2"/>
        </Grid>
      </Border>

      <!-- Sign-in panel -->
      <Grid Grid.Column="1" Margin="54,24,50,34">
        <Grid.RowDefinitions>
          <RowDefinition Height="Auto"/>
          <RowDefinition Height="*"/>
        </Grid.RowDefinitions>
        <StackPanel Grid.Row="0" Orientation="Horizontal" HorizontalAlignment="Right">
          <Button x:Name="BtnMin" Style="{StaticResource WindowButton}" Content="&#8211;" ToolTip="Minimize"/>
          <Button x:Name="BtnClose" Style="{StaticResource WindowButton}" Content="&#10005;" ToolTip="Close" Margin="4,0,0,0"/>
        </StackPanel>

        <StackPanel Grid.Row="1" VerticalAlignment="Center">
          <TextBlock x:Name="TxtTitle" Text="Welcome back" FontFamily="Bahnschrift SemiBold, Segoe UI" FontSize="30" Foreground="#F5F1E6"/>
          <TextBlock x:Name="TxtSubtitle" Text="Sign in to continue." Foreground="#94A398" FontSize="14" Margin="0,6,0,22"/>

          <TextBox x:Name="TxtUser" Style="{StaticResource Field}" MaxLength="16" ToolTip="Username"/>
          <TextBlock Text="Username" Foreground="#7F9184" FontSize="11" Margin="4,5,0,10"/>

          <PasswordBox x:Name="TxtPass" Style="{StaticResource SecretField}" MaxLength="128"/>
          <TextBlock x:Name="PassHint" Text="Password" Foreground="#7F9184" FontSize="11" Margin="4,5,0,10"/>

          <StackPanel x:Name="ConfirmPanel" Visibility="Collapsed">
            <PasswordBox x:Name="TxtConfirm" Style="{StaticResource SecretField}" MaxLength="128"/>
            <TextBlock Text="Confirm password" Foreground="#7F9184" FontSize="11" Margin="4,5,0,10"/>
          </StackPanel>

          <StackPanel x:Name="ResetPanel" Visibility="Collapsed" Margin="0,4,0,0">
            <TextBox x:Name="TxtResetToken" Style="{StaticResource Field}" MaxLength="600" ToolTip="Reset code from the service host"/>
            <TextBlock Text="Reset code" Foreground="#7F9184" FontSize="11" Margin="4,5,0,10"/>
            <PasswordBox x:Name="TxtResetPass" Style="{StaticResource SecretField}" MaxLength="128"/>
            <TextBlock Text="New password" Foreground="#7F9184" FontSize="11" Margin="4,5,0,10"/>
            <PasswordBox x:Name="TxtResetPass2" Style="{StaticResource SecretField}" MaxLength="128"/>
            <TextBlock Text="Confirm new password" Foreground="#7F9184" FontSize="11" Margin="4,5,0,10"/>
            <Button x:Name="BtnResetConfirm" Style="{StaticResource PrimaryButton}" Content="Set new password" Margin="0,6,0,0"/>
            <Button x:Name="BtnResetBack" Style="{StaticResource LinkButton}" Content="Back to sign in" Margin="0,8,0,0"/>
          </StackPanel>

          <TextBlock x:Name="TxtMessage" Foreground="#F08A76" FontSize="13" Margin="2,12,0,0" TextWrapping="Wrap" MinHeight="20"/>

          <Button x:Name="BtnPrimary" Style="{StaticResource PrimaryButton}" Content="Play" Margin="0,4,0,0" IsDefault="True"/>
          <Grid Margin="0,10,0,0">
            <Grid.ColumnDefinitions>
              <ColumnDefinition Width="*"/>
              <ColumnDefinition Width="*"/>
            </Grid.ColumnDefinitions>
            <Button x:Name="BtnSwitch" Grid.Column="0" Style="{StaticResource GhostButton}" Content="Create account" Margin="0,0,4,0"/>
            <Button x:Name="BtnGuest" Grid.Column="1" Style="{StaticResource GhostButton}" Content="Continue as guest" Margin="4,0,0,0"/>
          </Grid>
          <StackPanel Orientation="Horizontal" HorizontalAlignment="Center" Margin="0,8,0,0">
            <Button x:Name="BtnForgot" Style="{StaticResource LinkButton}" Content="Forgot password?" Margin="0,0,10,0"/>
            <Button x:Name="BtnDelete" Style="{StaticResource LinkButton}" Content="Delete account" Margin="10,0,0,0"/>
            <Button x:Name="BtnSignOut" Style="{StaticResource LinkButton}" Content="Sign out" Margin="10,0,0,0" ToolTip="Forget the saved sign-in on this PC"/>
          </StackPanel>

          <TextBox x:Name="TxtService" Style="{StaticResource Field}" Height="34" FontSize="12" Padding="10,6" MaxLength="180" Margin="0,14,0,0" ToolTip="Frontborne service address"/>
          <TextBlock Text="Service address (optional)" Foreground="#5F7064" FontSize="10" Margin="4,4,0,0"/>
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
    [System.Windows.MessageBox]::Show("The Frontborne launcher window could not be created.`n`n" + $_.Exception.Message, "Frontborne", "OK", "Error") | Out-Null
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
    (Get-Control 'TxtTitle').Text = if ($Create) { 'Create your account' } else { 'Welcome back' }
    (Get-Control 'TxtSubtitle').Text = if ($Create) { 'Pick a name and password.' } else { 'Sign in to continue.' }
    (Get-Control 'ConfirmPanel').Visibility = if ($Create) { [System.Windows.Visibility]::Visible } else { [System.Windows.Visibility]::Collapsed }
    (Get-Control 'BtnPrimary').Content = if ($Create) { 'Create and play' } else { 'Play' }
    (Get-Control 'BtnSwitch').Content = if ($Create) { 'I have an account' } else { 'Create account' }
    Show-Message '' '#F08A76'
    (Get-Control 'TxtPass').Password = ''
    (Get-Control 'TxtConfirm').Password = ''
}

function Set-ResetMode([bool]$Reset) {
    $show = [System.Windows.Visibility]::Visible
    $hide = [System.Windows.Visibility]::Collapsed
    if ($Reset) {
        (Get-Control 'TxtTitle').Text = 'Reset password'
        (Get-Control 'TxtSubtitle').Text = 'Enter your username, reset code and new password.'
    } else {
        (Get-Control 'TxtTitle').Text = if ($script:CreateMode) { 'Create your account' } else { 'Welcome back' }
        (Get-Control 'TxtSubtitle').Text = if ($script:CreateMode) { 'Pick a name and password.' } else { 'Sign in to continue.' }
    }
    (Get-Control 'ResetPanel').Visibility = if ($Reset) { $show } else { $hide }
    (Get-Control 'BtnResetConfirm').Visibility = if ($Reset) { $show } else { $hide }
    (Get-Control 'BtnResetBack').Visibility = if ($Reset) { $show } else { $hide }
    (Get-Control 'PassHint').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'TxtPass').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'ConfirmPanel').Visibility = if ($Reset -or -not $script:CreateMode) { $hide } else { $show }
    (Get-Control 'BtnPrimary').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'BtnSwitch').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'BtnForgot').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'BtnDelete').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'BtnGuest').Visibility = if ($Reset) { $hide } else { $show }
    (Get-Control 'BtnSignOut').Visibility = if ($Reset) { $hide } else { $show }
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
    try {
        $data = $raw | ConvertFrom-Json
    } catch {
        # Keep the damaged file and start from an empty list, so one bad byte does not lock
        # offline play out.
        try { Copy-Item -LiteralPath $script:AccountsFile -Destination ($script:AccountsFile + '.bad') -Force } catch { }
        return @()
    }
    if ($null -eq $data -or $null -eq $data.accounts) { return @() }
    return @($data.accounts)
}

function Save-Accounts($Accounts) {
    if (-not (Test-Path -LiteralPath $script:DataDir)) {
        New-Item -ItemType Directory -Path $script:DataDir -Force | Out-Null
    }
    $payload = [pscustomobject]@{ version = 1; accounts = @($Accounts) }
    Set-Content -LiteralPath $script:AccountsFile -Value ($payload | ConvertTo-Json -Depth 6) -Encoding UTF8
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
    } catch {
        try { Copy-Item -LiteralPath $script:SettingsFile -Destination ($script:SettingsFile + '.bad') -Force } catch { }
    }
}

function Save-LauncherSettings([string]$ServiceUrl) {
    try {
        if (-not (Test-Path -LiteralPath $script:DataDir)) {
            New-Item -ItemType Directory -Path $script:DataDir -Force | Out-Null
        }
        Set-Content -LiteralPath $script:SettingsFile -Value ([pscustomobject]@{ version = 1; serviceUrl = $ServiceUrl } | ConvertTo-Json -Depth 3) -Encoding UTF8
    } catch { }
}

function Save-Session([string]$ServiceUrl, [string]$User, [string]$Token) {
    try {
        if (-not (Test-Path -LiteralPath $script:DataDir)) {
            New-Item -ItemType Directory -Path $script:DataDir -Force | Out-Null
        }
        $payload = [pscustomobject]@{ version = 1; serviceUrl = $ServiceUrl; username = $User; token = $Token; saved = (Get-Date).ToString('o') }
        Set-Content -LiteralPath $script:SessionFile -Value ($payload | ConvertTo-Json -Depth 4) -Encoding UTF8
    } catch { }
}

function Invoke-ServiceJson([string]$Base, [string]$Path, $Body, [string]$Token = '') {
    try {
        $json = ConvertTo-Json -InputObject $Body -Compress
        # Base ends with '/' and Path starts with '/': join without the double slash.
        $uri = $Base.TrimEnd('/') + $Path
        $req = @{ Method = 'Post'; Uri = $uri; ContentType = 'application/json'; Body = $json; TimeoutSec = 4; UseBasicParsing = $true; ErrorAction = 'Stop' }
        if ($Token) { $req.Headers = @{ Authorization = ('Bearer ' + $Token) } }
        $data = Invoke-RestMethod @req
        return @{ ok = $true; status = 200; data = $data; error = ''; network = $false }
    } catch {
        $resp = $_.Exception.Response
        if ($null -eq $resp) {
            return @{ ok = $false; status = 0; data = $null; error = ('Cannot reach the service at ' + $Base); network = $true }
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
        if (-not $msg) { $msg = 'The service refused that (HTTP ' + $status + ').' }
        return @{ ok = $false; status = $status; data = $null; error = $msg; network = $false }
    }
}

function New-Salt {
    $bytes = New-Object byte[] 16
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return $bytes
}

function Get-PasswordHash([string]$Password, [byte[]]$Salt) {
    $kdf = New-Object System.Security.Cryptography.Rfc2898DeriveBytes($Password, $Salt, 100000)
    try { return $kdf.GetBytes(32) } finally { $kdf.Dispose() }
}

function Test-SameBytes([byte[]]$A, [byte[]]$B) {
    if ($null -eq $A -or $null -eq $B -or $A.Length -ne $B.Length) { return $false }
    $diff = 0
    for ($i = 0; $i -lt $A.Length; $i++) { $diff = $diff -bor ($A[$i] -bxor $B[$i]) }
    return ($diff -eq 0)
}

function Read-SavedSession {
    $script:SavedSession = $null
    if (-not (Test-Path -LiteralPath $script:SessionFile)) { return }
    try {
        $raw = Get-Content -LiteralPath $script:SessionFile -Raw -Encoding UTF8
        if ([string]::IsNullOrWhiteSpace($raw)) { return }
        $data = $raw | ConvertFrom-Json
        if ($null -eq $data) { return }
        if ($data.username -and $data.token -and ([string]$data.username) -match '^[A-Za-z0-9_]{2,16}$') {
            $script:SavedSession = $data
        }
    } catch { }
}

function Clear-SavedSession {
    $script:SavedSession = $null
    try { if (Test-Path -LiteralPath $script:SessionFile) { Remove-Item -LiteralPath $script:SessionFile -Force } } catch { }
}

function Get-GameBuild {
    $rules = Join-Path $script:GameRoot 'Shared\Game\Rules.hpp'
    if (-not (Test-Path -LiteralPath $rules)) { return 0 }
    try {
        $m = Select-String -LiteralPath $rules -Pattern 'kBuildNumber\s*=\s*(\d+)' | Select-Object -First 1
        if ($m) { return [int]$m.Matches[0].Groups[1].Value }
    } catch { }
    return 0
}

function Test-ServiceBuild([string]$Base) {
    # Ask the service which game build it requires. If the service is unreachable or old, the
    # normal sign-in path already reports it; this check only blocks a known-old game build.
    try {
        $uri = $Base.TrimEnd('/') + '/v1/status'
        $status = Invoke-RestMethod -Method Get -Uri $uri -TimeoutSec 3 -UseBasicParsing -ErrorAction Stop
        $min = 0
        try { $min = [int]$status.min_build } catch { $min = 0 }
        $build = Get-GameBuild
        if ($build -gt 0 -and $min -gt 0 -and $build -lt $min) {
            return @{ ok = $false; error = ('This game build (' + $build + ') is older than the service requires (' + $min + '). Download the latest main and run Build Frontborne.cmd.') }
        }
    } catch { }
    return @{ ok = $true; error = '' }
}

function Initialize-LauncherConfig {
    try {
        if (-not (Test-Path -LiteralPath $script:DataDir)) {
            New-Item -ItemType Directory -Path $script:DataDir -Force | Out-Null
        }
        if (-not (Test-Path -LiteralPath $script:SettingsFile)) {
            Save-LauncherSettings $script:ServiceUrl
        }
    } catch { }
}

function Start-Game([string]$ProfileName, [string]$ServiceUrl, [string]$Token) {
    if (-not (Test-Path -LiteralPath $script:ExePath)) {
        Show-Message 'Frontborne.exe was not found in bin. Run Build Frontborne.cmd first.' '#F08A76'
        return
    }
    if (-not (Test-Path -LiteralPath $script:DataWeapon)) {
        Show-Message 'Game data is missing from bin\data. Run Build Frontborne.cmd first.' '#F08A76'
        return
    }
    try {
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
        $psi.UseShellExecute = $false
        $proc = [System.Diagnostics.Process]::Start($psi)
        if ($null -eq $proc) {
            Show-Message 'Could not start Frontborne.exe. Check bin\Frontborne.exe.' '#F08A76'
            return
        }
        # Watch the first moment: a failed or crashing start comes back here with the exit code,
        # and the launcher stays open (Phase 0) so the player can try again, read the reason, or
        # pick offline / guest without reopening the launcher.
        if ($proc.WaitForExit(1500)) {
            $code = 0
            try { $code = $proc.ExitCode } catch { $code = -1 }
            Show-Message ('Frontborne.exe stopped right after start (exit code ' + $code + '). Check bin\game.log for the reason, then try again or run Build Frontborne.cmd.') '#F08A76'
            return
        }
        Show-Message 'Frontborne is running. This launcher stays open: press again to start another instance.' '#8FE08A'
    } catch {
        Show-Message ('Could not start Frontborne.exe: ' + $_.Exception.Message) '#F08A76'
    }
}

function Start-LocalAccount([string]$User, [string]$Pass, [string]$Confirm, [bool]$Create) {
    try {
        $accounts = @(Read-Accounts)
    } catch {
        Show-Message 'The local accounts file could not be read.' '#F08A76'
        return
    }
    $existing = $accounts | Where-Object { $_.username -ieq $User } | Select-Object -First 1
    if ($Create) {
        if ($existing) {
            Show-Message 'Offline, and that local profile already exists here. Sign in instead.' '#F08A76'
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
            Save-Accounts (@($accounts) + $entry)
        } catch {
            Show-Message ('Could not save the local profile: ' + $_.Exception.Message) '#F08A76'
            return
        }
        Start-Game $User '' ''
    } else {
        if (-not $existing -or -not $existing.salt -or -not $existing.hash) {
            Show-Message 'Service unreachable, and no local profile with that name exists. Check the service address or continue as guest.' '#F08A76'
            return
        }
        try {
            $salt = [Convert]::FromBase64String([string]$existing.salt)
            $expected = [Convert]::FromBase64String([string]$existing.hash)
            $actual = Get-PasswordHash $Pass $salt
        } catch {
            Show-Message 'The saved local profile is damaged.' '#F08A76'
            return
        }
        if (-not (Test-SameBytes $actual $expected)) {
            Show-Message 'Wrong password for that local profile.' '#F08A76'
            return
        }
        Start-Game $User '' ''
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

(Get-Control 'BtnSwitch').Add_Click({ Set-CreateMode (-not $script:CreateMode) })
(Get-Control 'BtnGuest').Add_Click({ Start-Game 'Recruit' '' '' })
(Get-Control 'BtnSignOut').Add_Click({
    Clear-SavedSession
    (Get-Control 'TxtUser').Text = ''
    (Get-Control 'TxtPass').Password = ''
    (Get-Control 'TxtConfirm').Password = ''
    Show-Message 'Signed out on this PC. The saved session was removed.' '#8FE08A'
    (Get-Control 'TxtUser').Focus() | Out-Null
})
(Get-Control 'BtnForgot').Add_Click({ Set-ResetMode $true })
(Get-Control 'BtnResetBack').Add_Click({ Set-ResetMode $false })

(Get-Control 'BtnResetConfirm').Add_Click({
    $user = (Get-Control 'TxtUser').Text.Trim()
    $token = (Get-Control 'TxtResetToken').Text.Trim()
    $pass = (Get-Control 'TxtResetPass').Password
    $pass2 = (Get-Control 'TxtResetPass2').Password
    $serviceText = Normalize-ServiceUrl ((Get-Control 'TxtService').Text)
    if (-not $serviceText) { Show-Message 'Service address must start with http:// or https://.' '#F08A76'; return }
    if ($user -notmatch '^[A-Za-z0-9_]{2,16}$') { Show-Message 'Username must be 2 to 16 letters, digits or underscore.' '#F08A76'; return }
    if (-not $token) { Show-Message 'Enter the reset code.' '#F08A76'; return }
    if ($pass.Length -lt 6) { Show-Message 'Password must be at least 6 characters.' '#F08A76'; return }
    if ($pass -ne $pass2) { Show-Message 'The two passwords are not the same.' '#F08A76'; return }
    (Get-Control 'TxtService').Text = $serviceText
    Save-LauncherSettings $serviceText
    Show-Message 'Checking the reset code...' '#C8B98E'
    $result = Invoke-ServiceJson $serviceText '/v1/account/reset/confirm' @{ username = $user; token = $token; new_password = $pass }
    if ($result.ok) {
        Set-ResetMode $false
        (Get-Control 'TxtPass').Password = $pass
        Show-Message 'Password changed. Sign in with the new password.' '#8FE08A'
    } else {
        Show-Message $result.error '#F08A76'
    }
})

(Get-Control 'BtnDelete').Add_Click({
    $user = (Get-Control 'TxtUser').Text.Trim()
    $pass = (Get-Control 'TxtPass').Password
    $serviceText = Normalize-ServiceUrl ((Get-Control 'TxtService').Text)
    if (-not $serviceText) { Show-Message 'Service address must start with http:// or https://.' '#F08A76'; return }
    if ($user -notmatch '^[A-Za-z0-9_]{2,16}$') { Show-Message 'Username must be 2 to 16 letters, digits or underscore.' '#F08A76'; return }
    if ($pass.Length -lt 6) { Show-Message 'Type the account password above to delete the account.' '#F08A76'; return }
    (Get-Control 'TxtService').Text = $serviceText
    Save-LauncherSettings $serviceText
    Show-Message 'Checking the account...' '#C8B98E'
    $signin = Invoke-ServiceJson $serviceText '/v1/session' @{ username = $user; password = $pass; platform = 'launcher' }
    if (-not $signin.ok) { Show-Message $signin.error '#F08A76'; return }
    $token = ''
    try { $token = [string]$signin.data.token } catch { }
    if (-not $token) { Show-Message 'The service answered without a session token. Try again.' '#F08A76'; return }
    $result = Invoke-ServiceJson $serviceText '/v1/account/delete' @{ password = $pass } $token
    if ($result.ok) {
        Show-Message 'Account deleted. You can create a new account now.' '#8FE08A'
        (Get-Control 'TxtPass').Password = ''
    } else {
        Show-Message $result.error '#F08A76'
    }
})

(Get-Control 'BtnPrimary').Add_Click({
    $user = (Get-Control 'TxtUser').Text.Trim()
    $pass = (Get-Control 'TxtPass').Password
    $confirm = (Get-Control 'TxtConfirm').Password
    $serviceText = Normalize-ServiceUrl ((Get-Control 'TxtService').Text)
    if (-not $serviceText) { Show-Message 'Service address must start with http:// or https://.' '#F08A76'; return }
    if ($user -notmatch '^[A-Za-z0-9_]{2,16}$') { Show-Message 'Username must be 2 to 16 letters, digits or underscore.' '#F08A76'; return }
    if ($pass.Length -lt 6) { Show-Message 'Password must be at least 6 characters.' '#F08A76'; return }
    if ($script:CreateMode -and $pass -ne $confirm) { Show-Message 'The two passwords are not the same.' '#F08A76'; return }
    (Get-Control 'TxtService').Text = $serviceText
    Save-LauncherSettings $serviceText
    Show-Message 'Checking the service...' '#C8B98E'
    $buildCheck = Test-ServiceBuild $serviceText
    if (-not $buildCheck.ok) { Show-Message $buildCheck.error '#F08A76'; return }
    Show-Message 'Signing in...' '#C8B98E'
    $path = if ($script:CreateMode) { '/v1/account/create' } else { '/v1/session' }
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
    if (-not $result.network) { Show-Message $result.error '#F08A76'; return }
    Start-LocalAccount $user $pass $confirm $script:CreateMode
})

if ($env:FRONTBORNE_SERVICE) {
    $envUrl = Normalize-ServiceUrl $env:FRONTBORNE_SERVICE
    if ($envUrl) { $script:ServiceUrl = $envUrl }
} else {
    Read-LauncherSettings
}
(Get-Control 'TxtService').Text = $script:ServiceUrl
Initialize-LauncherConfig
Read-SavedSession
if ($null -ne $script:SavedSession) {
    (Get-Control 'TxtUser').Text = [string]$script:SavedSession.username
    (Get-Control 'TxtSubtitle').Text = 'Sign in to continue, or press Sign out to forget the saved session on this PC.'
}
(Get-Control 'TxtUser').Focus() | Out-Null

$script:Win.ShowDialog() | Out-Null
