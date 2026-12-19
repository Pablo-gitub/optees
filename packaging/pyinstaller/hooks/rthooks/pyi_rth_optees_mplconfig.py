# Optees replacement for PyInstaller's ``pyi_rth_mplconfig`` runtime hook.
#
# PyInstaller's hook points MPLCONFIGDIR at a new temporary directory in every
# process, so each packaged start rebuilds Matplotlib's font cache. This hook
# keeps a per-user cache keyed by the Optees version and the bundle location,
# keeps an MPLCONFIGDIR that is already set, and falls back to PyInstaller's
# secure temporary directory when the cache cannot be written.
#
# optees.spec lists packaging/pyinstaller/hooks in ``hookspath``. Its
# rthooks.dat claims the ``matplotlib`` module before PyInstaller's built-in
# mapping, so this hook runs in place of pyi_rth_mplconfig.py, not after it.


def _pyi_rthook():
    import sys

    import _pyi_rth_utils.tempfile  # PyInstaller's run-time hook utilities module

    from optees import __version__
    from optees.core.matplotlib_cache import configure_frozen_matplotlib_cache

    configure_frozen_matplotlib_cache(
        version=__version__,
        bundle_root=sys._MEIPASS,
        make_temporary_directory=_pyi_rth_utils.tempfile.secure_mkdtemp,
    )


_pyi_rthook()
del _pyi_rthook
