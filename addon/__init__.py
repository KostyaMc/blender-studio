# SPDX-License-Identifier: GPL-3.0-or-later
def register():
    from . import assistant, cleanup, ui
    ui.register()
    cleanup.register()
    assistant.register()


def unregister():
    from . import assistant, cleanup, ui
    assistant.unregister()
    cleanup.unregister()
    ui.unregister()
