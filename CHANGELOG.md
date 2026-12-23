# Changelog

## Unreleased

- Serialize monitor discovery with wake-up so an unlock during a slow
  `hyprctl monitors` call restores the saved brightness and contrast.
- Check the patch and simulated displays on pull requests and pushes to main.

- Fix external monitors that stayed dark after a quick unlock: waking up now waits
  for a dimming that is still in progress, and then undoes it.
- `./install.sh` applies a newer version of the patch to a script that an older
  version already patched.
- Initial version: internal-only DPMS blank, DDC dim of external monitors, pacman hook.
