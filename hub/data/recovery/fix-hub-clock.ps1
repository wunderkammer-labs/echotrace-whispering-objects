$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$stick = Split-Path -Parent $MyInvocation.MyCommand.Path
$aliasName = 'echotrace-recovery'
$english = [Globalization.CultureInfo]::GetCultureInfo('en-US')

function Stop-Tool($message) {
    Write-Host $message
    exit 1
}

function Format-Time($milliseconds) {
    $moment = [DateTimeOffset]::FromUnixTimeMilliseconds([int64]$milliseconds).ToLocalTime()
    $moment.ToString("MMMM d, yyyy 'at' h:mm tt", $english)
}

function Quote-Argument($value) {
    '"' + ($value -replace '(\\*)"', '$1$1\"') + '"'
}

function Start-Quietly($program, $arguments) {
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = $program
    $start.Arguments = ($arguments | ForEach-Object { Quote-Argument $_ }) -join ' '
    $start.UseShellExecute = $false
    $start.RedirectStandardInput = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    [Diagnostics.Process]::Start($start)
}

function Invoke-Quietly($program, $arguments) {
    $process = Start-Quietly $program $arguments
    $process.StandardInput.Close()
    $process.StandardOutput.ReadToEnd() | Out-Null
    $process.StandardError.ReadToEnd() | Out-Null
    $process.WaitForExit()
    $process.ExitCode -eq 0
}

function Ask-Hub($payload) {
    $arguments = @(
        '-F', 'none', '-T', '-p', '22223', '-i', $key,
        '-o', 'StrictHostKeyChecking=yes', '-o', 'GlobalKnownHostsFile=none',
        '-o', 'UpdateHostKeys=no', '-o', 'CheckHostIP=no', '-o', 'HostKeyAlgorithms=ssh-ed25519',
        '-o', "HostKeyAlias=$aliasName", '-o', "UserKnownHostsFile=""$knownHosts""",
        '-o', 'IdentitiesOnly=yes', '-o', 'ClearAllForwardings=yes',
        '-o', 'PreferredAuthentications=publickey', '-o', 'ConnectTimeout=10',
        '-o', 'BatchMode=yes', '-l', $aliasName, '--', $hubAddress
    )
    $process = Start-Quietly $ssh $arguments
    $process.StandardInput.Write($payload + "`n")
    $process.StandardInput.Close()
    $output = $process.StandardOutput.ReadToEnd()
    $problem = $process.StandardError.ReadToEnd()
    $process.WaitForExit()
    if (-not $output.Trim()) {
        if ($problem -match 'host key verification failed|REMOTE HOST IDENTIFICATION') {
            Stop-Tool 'This stick belongs to a different hub. Use the recovery stick made on this hub.'
        }
        if ($problem -match 'permission denied') {
            Stop-Tool "The hub didn't accept this stick. Use the newest recovery stick made on this hub."
        }
        Stop-Tool "Couldn't reach the hub at $hubAddress. Check that this computer is on the museum's staff network and the hub is switched on, then try again."
    }
    $reply = $output | ConvertFrom-Json
    if ($reply.error -eq 'Recovery is unavailable') {
        Stop-Tool 'The hub is still starting. Wait a minute, then try again.'
    }
    if ($reply.error) {
        Stop-Tool "The hub couldn't make that change. If the exhibit is open, close it, then try again."
    }
    $reply
}

Write-Host 'Fix the echotrace hub clock'
Write-Host ''

$sshCommand = Get-Command ssh.exe -ErrorAction SilentlyContinue
$keygenCommand = Get-Command ssh-keygen.exe -ErrorAction SilentlyContinue
if (-not $sshCommand -or -not $keygenCommand) {
    Stop-Tool "This computer doesn't have the OpenSSH Client. In Windows Settings, open Optional features, add OpenSSH Client, then try again."
}
$ssh = $sshCommand.Source
$keygen = $keygenCommand.Source

$recoveryKey = Join-Path $stick 'recovery-key'
$hubKey = Join-Path $stick 'hub-key.pub'
if (-not (Test-Path $recoveryKey) -or -not (Test-Path $hubKey)) {
    Stop-Tool 'This stick is missing its recovery files. Make a new recovery stick on the hub.'
}

$work = Join-Path ([IO.Path]::GetTempPath()) ('echotrace-recovery-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
try {
    $key = (Join-Path $work 'key') -replace '\\', '/'
    $knownHosts = (Join-Path $work 'known_hosts') -replace '\\', '/'
    Copy-Item $recoveryKey $key
    $pin = ((Get-Content $hubKey -Raw).Trim() -split '\s+')[0..1] -join ' '
    [IO.File]::WriteAllText($knownHosts, "$aliasName $pin`n", [Text.Encoding]::ASCII)

    Write-Host 'Type the recovery passphrase, the one used when this stick was made.'
    $tries = 0
    while ($true) {
        $secret = Read-Host 'Recovery passphrase' -AsSecureString
        $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
        try {
            $passphrase = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
        } finally {
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
        }
        $unlocked = Invoke-Quietly $keygen @('-q', '-p', '-P', $passphrase, '-N', '', '-f', $key)
        $passphrase = $null
        if ($unlocked) { break }
        $tries += 1
        if ($tries -ge 3) {
            Stop-Tool "That passphrase didn't work. Find the recovery passphrase, then try again."
        }
        Write-Host "That passphrase didn't work. Try again."
    }

    Write-Host ''
    $hubAddress = Read-Host 'Hub address (press Enter for echotrace.local)'
    if (-not $hubAddress) { $hubAddress = 'echotrace.local' }

    Write-Host ''
    Write-Host '1  Check the hub clock'
    Write-Host "2  Set the hub clock to this computer's time"
    Write-Host "3  Renew the hub's security certificates"
    $choice = Read-Host 'Type 1, 2 or 3, then press Enter'
    Write-Host ''

    switch ($choice) {
        '1' {
            $reply = Ask-Hub '{"action":"status"}'
            Write-Host "The hub clock reads $(Format-Time $reply.clock_ms)."
            Write-Host "This computer reads $(Format-Time ([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()))."
            if ($reply.pause) { Write-Host 'The hub is paused until its clock or certificates are fixed.' }
        }
        '2' {
            $now = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
            $reply = Ask-Hub "{`"action`":`"set_time`",`"utc_ms`":$now}"
            if ($reply.queued) {
                Write-Host "The hub clock is set to $(Format-Time $now). The hub finishes the fix when it restarts."
            } elseif ($reply.verified) {
                Write-Host "The hub clock is set to $(Format-Time $now). The dashboard opens again."
            } else {
                Ask-Hub '{"action":"renew_certificates"}' | Out-Null
                Write-Host "The hub clock is set to $(Format-Time $now) and its certificates are renewed. The dashboard opens again."
            }
        }
        '3' {
            $reply = Ask-Hub '{"action":"renew_certificates"}'
            if ($reply.queued) {
                Write-Host 'The certificates are renewed. The hub finishes the fix when it restarts.'
            } else {
                Write-Host 'The certificates are renewed. The dashboard opens again.'
            }
        }
        default {
            Stop-Tool 'Type 1, 2 or 3. Open the tool again to try again.'
        }
    }
} finally {
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}
