# Agent Harness Performance Tracker: fetches the installer from Home Assistant and
# runs it. It shows every change and asks before making it.
& {
  $ErrorActionPreference = 'Stop'
  $ProgressPreference = 'SilentlyContinue'
  $url = '@URL@'
  $own = Join-Path $HOME '.config\ha-harness-tracker\python'
  $dir = Join-Path ([IO.Path]::GetTempPath()) ('harness-tracker-' + [guid]::NewGuid())
  New-Item -ItemType Directory -Path $dir | Out-Null
  try {
    $python = @()
    foreach ($try in @('py', '-3'), @('python'), @('python3'), @("$own\python.exe")) {
      if (-not (Get-Command $try[0] -ErrorAction SilentlyContinue)) { continue }
      $flags = @($try | Select-Object -Skip 1)
      try { & $try[0] @flags -c 'import sys; sys.exit(sys.version_info < (3, 10))' *> $null } catch { continue }
      if ($LASTEXITCODE -eq 0) { $python = $try; break }
    }
    if (-not $python) {
      Write-Host "Python was not found. The hooks need it, so a copy from python.org (12 MB) goes in $own."
      [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
      Invoke-WebRequest -UseBasicParsing -Uri '@PYTHON@' -OutFile "$dir\python.zip"
      if ((Get-FileHash "$dir\python.zip" -Algorithm SHA256).Hash -ne '@PYTHON_SHA256@') { throw 'The copy of Python did not match its checksum, so it was not used.' }
      Expand-Archive "$dir\python.zip" $own -Force
      $python = @("$own\python.exe")
    }
    Invoke-WebRequest -UseBasicParsing -Uri "$url@CONNECT@.pyz" -OutFile "$dir\connect.pyz"
    $flags = @($python | Select-Object -Skip 1)
    & $python[0] @flags -I "$dir\connect.pyz" @ARGS@
    # Not kept when the hooks do not use it: the answer was no, or this disconnected.
    if ((Test-Path $own) -and -not (Test-Path "$own\..\computer.json")) { Remove-Item -Recurse -Force $own }
  } catch {
    Write-Host "It did not work: $($_.Exception.Message)"
  } finally {
    Remove-Item -Recurse -Force $dir
  }
}
