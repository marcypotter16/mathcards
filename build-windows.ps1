param([switch]$SkipCompile, [string]$OutputDirectory = 'build')

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$build = Join-Path $root 'build'
$output = [System.IO.Path]::Combine($root, $OutputDirectory)
$python = Join-Path $build '.venv/Scripts/python.exe'
$dist = Join-Path $output 'main.dist'
$typstRelease = Join-Path $build 'typst-release'
$typstName = 'typst-x86_64-pc-windows-msvc'
$typstDirectory = Join-Path $typstRelease $typstName
$typst = Join-Path $typstDirectory 'typst.exe'
$typstUrl = "https://github.com/typst/typst/releases/download/v0.14.2/$typstName.zip"
$typstHash = '51353994ac83218c3497052e89b2c432c53b9d4439cdc1b361e2ea4798ebfc13'

function Invoke-Step([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program exited with code $LASTEXITCODE." }
}

Push-Location -LiteralPath $root
try {
    New-Item -ItemType Directory -Force -Path $typstRelease | Out-Null
    $typstZip = Join-Path $typstRelease "$typstName.zip"
    if (-not (Test-Path -LiteralPath $typstZip)) {
        Invoke-WebRequest -UseBasicParsing -Uri $typstUrl -OutFile $typstZip
    }
    if ((Get-FileHash -LiteralPath $typstZip -Algorithm SHA256).Hash -ine $typstHash) {
        throw "The Typst release archive did not match its published checksum: $typstZip"
    }
    Expand-Archive -LiteralPath $typstZip -DestinationPath $typstRelease -Force

    if (-not $SkipCompile) {
        $env:UV_PROJECT_ENVIRONMENT = Join-Path $build '.venv'
        $uvCache = Join-Path $root '.uv-cache-codex'
        Invoke-Step 'uv' @('--cache-dir', $uvCache, 'sync', '--frozen', '--no-dev', '--no-install-project')
        Invoke-Step 'uv' @('--cache-dir', $uvCache, 'pip', 'install', '--python', $python,
                           'Nuitka==4.4.4', 'ordered-set==4.1.0', 'zstandard==0.26.0')

        $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
        $visualStudio = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
        if (-not $visualStudio) { throw 'Visual Studio with x64 C++ tools and a Windows SDK is required.' }
        & (Join-Path $visualStudio 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation
        Get-Command cl,rc -ErrorAction Stop | Out-Null
        $env:NUITKA_CACHE_DIR = Join-Path $build '.nuitka-cache'
        # Ship the math libraries as bytecode in Nuitka's bundled Python runtime.
        Invoke-Step $python @('-m', 'nuitka', '--mode=standalone', "--output-dir=$output", '--msvc=latest',
                              '--jobs=6', '--lto=no', '--windows-console-mode=attach', '--assume-yes-for-downloads',
                              '--noinclude-custom-mode=sympy:bytecode', '--noinclude-custom-mode=mpmath:bytecode',
                              '--include-data-dir=assets=assets', '--include-data-dir=mathcards/shaders=mathcards/shaders',
                              "--report=$(Join-Path $output 'nuitka-report.xml')", 'main.py')
    }

    if (-not (Test-Path -LiteralPath (Join-Path $dist 'main.exe'))) {
        throw "Nuitka did not produce an executable in $dist."
    }
    $seed = Join-Path $dist 'assets/formula-cache'
    Invoke-Step $python @('-B', '-m', 'mathcards.prebuild_formulas', '--typst', $typst, '--output', $seed)

    $distTypst = Join-Path $dist 'typst'
    $distLicenses = Join-Path $dist 'licenses'
    New-Item -ItemType Directory -Force -Path $distTypst, $distLicenses | Out-Null
    Copy-Item -LiteralPath $typst -Destination (Join-Path $distTypst 'typst.exe') -Force
    Copy-Item -Path (Join-Path $root 'licenses/*') -Destination $distLicenses -Force
    Copy-Item -LiteralPath (Join-Path $typstDirectory 'LICENSE') -Destination (Join-Path $distLicenses 'Typst-LICENSE.txt') -Force
    Copy-Item -LiteralPath (Join-Path $typstDirectory 'NOTICE') -Destination (Join-Path $distLicenses 'Typst-NOTICE.txt') -Force
    $pythonLicense = & $python -c "import sys; from pathlib import Path; print(Path(sys.base_prefix) / 'LICENSE.txt')"
    Copy-Item -LiteralPath $pythonLicense -Destination (Join-Path $distLicenses 'Python-LICENSE.txt') -Force

    $installed = Join-Path $build '.venv/Lib/site-packages'
    foreach ($package in @('raylib', 'sympy', 'cffi', 'mpmath', 'pycparser', 'nuitka')) {
        $metadata = Get-ChildItem -LiteralPath $installed -Directory -Filter "$package-*.dist-info"
        $notices = Get-ChildItem -LiteralPath $metadata.FullName -Recurse -File |
            Where-Object Name -Match '^(LICEN[CS]E|COPYING|NOTICE)'
        if (-not $notices) { throw "No license found for $package." }
        foreach ($notice in $notices) {
            $destination = Join-Path $distLicenses "$package-$($notice.Name)"
            Copy-Item -LiteralPath $notice.FullName -Destination $destination -Force
        }
    }
    Write-Output "Standalone build: $dist"
} finally {
    Pop-Location
}
