@echo off

setlocal

set LOCAL_PATH=%~dp0

set VERSION_FILE=%LOCAL_PATH%Util\ContentVersions.txt
set CONTENT_DIR=%LOCAL_PATH%Unreal\CarlaUE4\Content

:arg-parse
if not "%1"=="" (
    if "%1"=="-h" (
    	goto help
    )
    if "%1"=="--help" (
    	goto help
    )
    shift
    goto :arg-parse
)

if not exist "%CONTENT_DIR%" (
	echo Creating %CONTENT_DIR% folder...
	mkdir %CONTENT_DIR%
)

FOR /F "tokens=2" %%i in (%VERSION_FILE%) do (
	set HASH=%%i
)
set URL=https://drive.google.com/open?id=%HASH%

FOR /F "tokens=1 delims=:" %%i in (%VERSION_FILE%) do (
	set ASSETS_VERSION=%%i
)

goto success

:success
	echo.
	echo.
	echo  ###########
	echo  # SUCCESS #
	echo  ###########
	echo.
	echo  IMPORTANT!
	echo.
	echo  You only need the ASSET PACK with all the meshes and textures.
	echo.
	echo  This script provides the assets for CARLA %ASSETS_VERSION%
	echo  If you want another asset version, search it in %VERSION_FILE%.
	echo  You can download the assets from here:
	echo.
	echo    %URL%
	echo.
	echo  Unzip it in the "%CONTENT_DIR%" folder.
	echo  After that, please run the "Rebuild.bat".

	goto eof

:help
	echo  --------
	echo    HELP
	echo  --------
	echo.
	echo  Commands:
	echo    -h, --help          -^> Shows this dialog.

	goto eof

:eof
	endlocal
