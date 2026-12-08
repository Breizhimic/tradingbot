@echo off
REM ===================================================================
REM  Lancement du robot de trading.
REM
REM  Ecrit pour le planificateur de taches Windows, qui demarre le
REM  programme dans un contexte different d'une console : pas de
REM  repertoire courant utile, pas d'environnement virtuel actif, pas
REM  de console pour repondre a une question.
REM
REM  Le bot gere le dernier point de lui-meme (voir
REM  SOLDER_POSITIONS_A_L_ARRET) ; ce script gere les deux autres.
REM
REM  L'attente des prerequis est deleguee a attendre_prerequis.py :
REM  le 25/08, la tache s'est declenchee a 08h30 alors que Gateway
REM  n'etait pas lance, et le refus immediat a coute la seance.
REM
REM  Usage manuel   :  lancer_bot.bat
REM  Usage planifie :  voir la commande schtasks dans le README
REM ===================================================================

cd /d "%~dp0"

set JOURNAL=logs\lancement.log
if not exist logs mkdir logs

echo. >> "%JOURNAL%"
echo ================================================== >> "%JOURNAL%"
echo Lancement du %date% a %time% >> "%JOURNAL%"

if not exist "venv\Scripts\python.exe" (
    echo ERREUR : venv introuvable dans %cd% >> "%JOURNAL%"
    exit /b 1
)

REM --- Attendre Redis et Gateway plutot que d'abandonner --------------
REM Le script journalise lui-meme et notifie en cas d'abandon.
venv\Scripts\python.exe attendre_prerequis.py >> "%JOURNAL%" 2>&1
if errorlevel 1 (
    echo Prerequis absents — bot non demarre >> "%JOURNAL%"
    exit /b 1
)

echo Demarrage du bot >> "%JOURNAL%"
venv\Scripts\python.exe main.py >> "%JOURNAL%" 2>&1

echo Bot termine avec le code %errorlevel% le %date% a %time% >> "%JOURNAL%"
exit /b %errorlevel%
