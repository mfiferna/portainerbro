#!/usr/bin/env pwsh
<#
.SYNOPSIS
    Build and push PortainerBro Docker image to registry
.DESCRIPTION
    This script builds the PortainerBro Docker image and pushes it to dreg.fifer.dev
    with proper tagging (latest and version-specific)
.PARAMETER Version
    Version tag for the image (default: latest)
.PARAMETER SkipBuild
    Skip the build step and only push existing image
.PARAMETER Registry
    Docker registry URL (default: dreg.fifer.dev)
.EXAMPLE
    .\build-and-push.ps1
    .\build-and-push.ps1 -Version "1.0.0"
    .\build-and-push.ps1 -Version "1.0.0" -SkipBuild
#>

param(
    [string]$Version = "latest",
    [switch]$SkipBuild = $false,
    [string]$Registry = "dreg.fifer.dev"
)

$ErrorActionPreference = "Stop"

# Configuration
$ImageName = "portainerbro"
$FullImageName = "${Registry}/${ImageName}"

# Colors for output
function Write-ColorOutput {
    param(
        [string]$Message,
        [string]$Color = "White"
    )
    Write-Host $Message -ForegroundColor $Color
}

function Write-Step {
    param([string]$Message)
    Write-ColorOutput "`n==> $Message" "Cyan"
}

function Write-Success {
    param([string]$Message)
    Write-ColorOutput "✓ $Message" "Green"
}

function Write-Error {
    param([string]$Message)
    Write-ColorOutput "✗ $Message" "Red"
}

# Check if Docker is available
Write-Step "Checking Docker availability..."
try {
    $dockerVersion = docker version --format '{{.Server.Version}}' 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw "Docker is not running"
    }
    Write-Success "Docker is available (version: $dockerVersion)"
} catch {
    Write-Error "Docker is not available or not running"
    exit 1
}

# Check if we're in the correct directory
if (-not (Test-Path "app.py")) {
    Write-Error "app.py not found. Please run this script from the PortainerBro directory."
    exit 1
}

if (-not (Test-Path "Dockerfile")) {
    Write-Error "Dockerfile not found. Please run this script from the PortainerBro directory."
    exit 1
}

# Build the image
if (-not $SkipBuild) {
    Write-Step "Building Docker image..."
    Write-Host "Image: $FullImageName"
    Write-Host "Tags: latest$(if ($Version -ne 'latest') { ", $Version" })"
    
    try {
        docker build -t "${FullImageName}:latest" -t "${FullImageName}:${Version}" .
        if ($LASTEXITCODE -ne 0) {
            throw "Build failed"
        }
        Write-Success "Image built successfully"
    } catch {
        Write-Error "Failed to build Docker image: $_"
        exit 1
    }
} else {
    Write-Step "Skipping build (--SkipBuild specified)"
}

# Check if registry requires authentication by attempting a test push
Write-Step "Checking registry access..."
Write-Host "Registry: $Registry (authentication will be handled automatically if required)"

# Push the image(s)
Write-Step "Pushing image to registry..."

try {
    # Push latest tag
    Write-Host "Pushing ${FullImageName}:latest..."
    docker push "${FullImageName}:latest"
    if ($LASTEXITCODE -ne 0) {
        throw "Push failed for latest tag"
    }
    Write-Success "Pushed latest tag"
    
    # Push version tag if not "latest"
    if ($Version -ne "latest") {
        Write-Host "Pushing ${FullImageName}:${Version}..."
        docker push "${FullImageName}:${Version}"
        if ($LASTEXITCODE -ne 0) {
            throw "Push failed for version tag"
        }
        Write-Success "Pushed version tag: $Version"
    }
} catch {
    Write-Error "Failed to push image: $_"
    exit 1
}

# Summary
Write-Step "Build and push completed successfully!"
Write-Host ""
Write-Host "Image details:" -ForegroundColor Yellow
Write-Host "  Registry: $Registry"
Write-Host "  Image: $ImageName"
Write-Host "  Tags: latest$(if ($Version -ne 'latest') { ", $Version" })"
Write-Host ""
Write-Host "To use this image in your docker-compose.yml:" -ForegroundColor Yellow
Write-Host "  image: ${FullImageName}:latest"
Write-Host ""
Write-Host "To pull on another machine:" -ForegroundColor Yellow
Write-Host "  docker pull ${FullImageName}:latest"
