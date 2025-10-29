@echo off
echo Creando estructura de cocoAI en G:\cocoAI2\...

REM Crear carpeta principal
mkdir G:\cocoAI2
cd G:\cocoAI2

REM Crear server.py vacio
type nul > server.py

REM Crear requirements.txt vacio (lo llenaremos en el siguiente paso)
type nul > requirements.txt

REM Crear carpeta data
mkdir data

REM Archivos en data (vacíos)
cd data
type nul > coco_memory.db
mkdir chroma_db
type nul > users_memory.db
type nul > agentes_memory.db
cd ..

REM Crear carpeta app
mkdir app

REM app/main.py
mkdir app\tutoriales
mkdir app\tutoriales\loterias
mkdir app\tutoriales\python
mkdir app\api
type nul > app\main.py
type nul > app\api\router.py
type nul > app\api\voice.py
type nul > app\api\tts.py
type nul > app\api\hotword.py
mkdir app\agents
type nul > app\agents\base.py
type nul > app\agents\coco.py
mkdir app\core
type nul > app\core\simple_auth.py
mkdir app\db
type nul > app\db\database.py
mkdir app\models
type nul > app\models\user.py
mkdir app\services
type nul > app\services\lang_detector.py
type nul > app\services\piper_tts.py
mkdir app\static
type nul > app\static\main.js
mkdir app\static\css
type nul > app\static\css\style.css
type nul > app\static\index.html
type nul > app\static\control.html
mkdir app\static\js
mkdir app\static\img

REM Crear carpeta assets
mkdir assets
mkdir assets\voice
mkdir assets\voice\piper
mkdir assets\lang

echo ¡Estructura creada exitosamente! Verifica en C:\cocoAI2\
pause