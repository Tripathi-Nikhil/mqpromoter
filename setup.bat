@echo off
REM Setup script for IBM MQ Cluster Project (Windows)
REM This script helps initialize the project with proper security

echo ==========================================
echo IBM MQ Cluster Project Setup
echo ==========================================
echo.

REM Check if .env already exists
if exist ".env" (
    echo WARNING: .env file already exists!
    set /p OVERWRITE="Do you want to overwrite it? (y/N): "
    if /i not "%OVERWRITE%"=="y" (
        echo Setup cancelled.
        exit /b 0
    )
)

REM Copy .env.example to .env
echo Creating .env file from template...
copy .env.example .env >nul

echo.
echo .env file created successfully!
echo.
echo IMPORTANT: You must now edit the .env file and replace all placeholder values:
echo    - ^<your-qm1-password^>
echo    - ^<your-qm2-password^>
echo    - ^<your-qm3-password^>
echo    - ^<your-qm4-password^>
echo    - ^<your-mqweb-password^>
echo    - ^<your-mqpromoter-password^>
echo    - ^<your-secret-key^>
echo    - ^<your-grafana-password^>
echo    - ^<your-mq-password^>
echo.
echo Tip: Generate strong passwords using PowerShell:
echo    -join ((48..57) + (65..90) + (97..122) ^| Get-Random -Count 32 ^| %% {[char]$_})
echo.
echo For more information, see SECURITY.md
echo.

REM Check if SSL directories exist
echo Checking SSL certificate directories...
set MISSING_SSL=0

if not exist "docker\qm1\ssl" (
    echo    WARNING: Missing docker\qm1\ssl
    set MISSING_SSL=1
) else (
    echo    Found: docker\qm1\ssl
)

if not exist "docker\qm2\ssl" (
    echo    WARNING: Missing docker\qm2\ssl
    set MISSING_SSL=1
) else (
    echo    Found: docker\qm2\ssl
)

if not exist "docker\qm3\ssl" (
    echo    WARNING: Missing docker\qm3\ssl
    set MISSING_SSL=1
) else (
    echo    Found: docker\qm3\ssl
)

if not exist "docker\qm4\ssl" (
    echo    WARNING: Missing docker\qm4\ssl
    set MISSING_SSL=1
) else (
    echo    Found: docker\qm4\ssl
)

if not exist "docker\mqweb\ssl" (
    echo    WARNING: Missing docker\mqweb\ssl
    set MISSING_SSL=1
) else (
    echo    Found: docker\mqweb\ssl
)

if %MISSING_SSL%==1 (
    echo.
    echo WARNING: Some SSL directories are missing.
    echo    You need to create them and add your SSL certificates before starting the services.
)

echo.
echo ==========================================
echo Setup Complete!
echo ==========================================
echo.
echo Next steps:
echo 1. Edit .env and replace all placeholder values
echo 2. Add SSL certificates to the ssl\ directories
echo 3. Run: docker-compose up -d
echo.
pause
