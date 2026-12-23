Tugboat Flasher
=========

Back up, restore and reinstall the firmware of an M-VAVE FM-1 or SMK-37
Pro / Elite, and install m-bootloader.

1. Extract this zip and run tugboat-flasher.exe.
   The first time, Windows may say "Windows protected your PC": choose
   "More info", then "Run anyway".
2. Put the unit in download mode and connect it with a USB data cable:
   - with m-bootloader: hold REC (SMK-37: SEQ REC) while switching on;
   - Felucca, SLOOP, Snoop37: hold OCT- and OCT+ for 5 s while it runs.
   When Tugboat Flasher finds it, Windows asks to let Tugboat Flasher make changes:
   it needs administrator rights to send the unit commands.
3. Choose "Back up the whole flash", then "Save full backup" to pick a
   folder and filename. Keep the .bin and .json together. Automatic
   backups go to Documents\Tugboat Flasher\backups.

If Direct3D 12 returns an error at startup, Tugboat Flasher tries Windows' software
renderer (WARP), then OpenGL. To use only WARP, set the environment
variable TUGFLASHER_SOFTWARE_DRAWING to 1. Remove it or set it to 0 to
restore automatic selection.

If a fallback opens the window, the operation log shows what failed and
which renderer worked. Use COPY to share the log. If the graphics library
panics during startup, Tugboat Flasher shows the error and exits without trying
another renderer. Press Ctrl+C in the error dialog to copy the details.

To check whether wgpu's indirect call validation prevents startup, run
this once in Command Prompt from the extracted folder:

    cmd /c "set WGPU_VALIDATION_INDIRECT_CALL=0&& tugboat-flasher.exe"

Compare the operation log or error dialog with a normal start. This
changes graphics validation for that launch only.

More: https://github.com/tugboat-synth/tugboat-flasher
