# core/checks - "does each tool still work?", runnable from source, from
# tests.sh and inside a built app (`Srboli --functest`, or Settings).
#
# Each check does real work on throw-away files in its own folder. It never
# touches the user's data, shuts the computer down, notifies, plays sound or
# uses the network.
#
# A screen can bring its own check (also one added by someone else): put
#     def self_check(ctx): ...
# in its module. ctx.folder is an empty folder to work in; raise to fail,
# call ctx.skip("why") if it cannot run here.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from core.checks.runner import check, main, run, run_app  # noqa: F401
