# Refresh T3 after changing PATH

An already-running T3 process can keep the PATH it had before Git or GitHub CLI was
installed. A successful shell outside T3 does not prove that T3's current process
has the new environment.

First verify the persistent user PATH and the binary's absolute path. Then restart T3
in a way that survives its own process stopping.

## Windows

1. Identify the T3 scheduled task that starts `t3.exe __service-launcher`.
2. Start a one-shot, current-user `InteractiveToken`/`Limited` scheduled task as a
   helper outside T3's process tree.
3. Let the helper invoke the official command:

   ```powershell
   & "$HOME\.t3\runtime\versions\<version>\t3.exe" service restart
   ```

4. Wait for a new `t3.exe serve` PID, reconnect in a new T3 turn, and run
   `Get-Command git` and `git --version` without changing PATH in that process.
5. Delete the helper task and script after recording only non-sensitive status.

Do not launch a delayed child directly from the T3 shell if stopping T3 would also
terminate that child.

## macOS and Linux

Use the installed T3 service manager or the same start command used by the current T3
instance. Start the restart helper outside T3's process tree, then verify from a new T3
turn. If T3 runs under launchd or systemd, let that supervisor recreate the process.
