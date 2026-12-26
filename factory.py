"""Application factory — wires the full stack without starting the server."""

from __future__ import annotations

import logging
import mimetypes
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from trame.app import get_server

from app_config import AppConfig, configure_app
from constants import INTERACTION_QUALITY_PRESETS
from diagnostics import set_devtools_enabled
from file_operations import FileOperationService
from file_utils import get_vtk_files_from_data_folder
from handler_registration import register_app_handlers
from native_pvsm import relocated_state
from paraview_runtime import ParaViewRuntime
from runtime_setup import RuntimeContext, create_runtime_context
from state_setup import initialize_state, resolve_initial_file
from trame_vtk_patches import apply_all as apply_trame_vtk_patches
from ui import build_ui
from view_controls import ViewControllerProxy

SUPPORTED_VTK_EXTENSIONS = (".pvd", ".pvtu", ".vtu", ".vtk")
LOGGER = logging.getLogger(__name__)


@dataclass
class AppComponents:
    """All wired application objects, ready for server.start()."""

    server: Any
    state: Any
    ctrl: Any
    config: AppConfig
    runtime_context: RuntimeContext
    view_controls: ViewControllerProxy
    paraview_runtime: ParaViewRuntime
    file_operations: FileOperationService


def create_app(
    *,
    config: AppConfig | None = None,
    server: Any = None,
) -> AppComponents:
    """Wire the full application stack without starting the server.

    Pass ``config`` to bypass CLI argument parsing (required in tests).
    Pass ``server`` to reuse an existing Trame server instance.
    """
    if config is None:
        config = configure_app()
    set_devtools_enabled(config.devtools_enabled)

    # Must run before any client connects and the web protocols are registered.
    apply_trame_vtk_patches()

    runtime_context = create_runtime_context(config)
    data_directory = config.data_directory

    available_files = get_vtk_files_from_data_folder(data_directory)
    initial_file = resolve_initial_file(config.file, available_files)

    if server is None:
        server = get_server(f"app-{uuid4().hex[:8]}", client_type="vue2")
    state = server.state
    ctrl = server.controller

    view_controls = ViewControllerProxy(
        ctrl,
        state,
        devtools_enabled=config.devtools_enabled,
    )

    initialize_state(
        state,
        available_files=available_files,
        initial_file=initial_file,
        pv_backend=runtime_context.pv_backend,
    )

    build_ui(server, runtime_context.render_target)

    paraview_runtime = ParaViewRuntime(
        state=state,
        pv_backend=runtime_context.pv_backend,
        edit_session=runtime_context.edit_session,
        output_window=runtime_context.pv_output_window,
        call_view_update=view_controls.update,
        call_view_replace=view_controls.replace,
    )

    file_operations = FileOperationService(
        state=state,
        data_directory=data_directory,
        pv_backend=paraview_runtime.pv_backend,
        edit_session=paraview_runtime.edit_session,
    )
    file_operations.refresh_available_state_files()

    register_app_handlers(
        ctrl=ctrl,
        state=state,
        paraview_runtime=paraview_runtime,
        file_operations=file_operations,
        interaction_quality_presets=INTERACTION_QUALITY_PRESETS,
        view_controls=view_controls,
    )

    return AppComponents(
        server=server,
        state=state,
        ctrl=ctrl,
        config=config,
        runtime_context=runtime_context,
        view_controls=view_controls,
        paraview_runtime=paraview_runtime,
        file_operations=file_operations,
    )


def make_download_handler(data_directory: str):
    """Return an aiohttp request handler that serves files from data_directory."""

    async def _handle(request):
        from aiohttp.web import Response

        file_param = request.rel_url.query.get("file", "").strip()
        if not file_param:
            return Response(status=400, text="Missing file parameter")
        data_dir_abs = os.path.realpath(data_directory)
        abs_path = (
            os.path.realpath(file_param)
            if os.path.isabs(file_param)
            else os.path.realpath(os.path.join(data_dir_abs, file_param))
        )
        if not abs_path.startswith(data_dir_abs + os.sep):
            return Response(status=403, text="Forbidden")
        if not os.path.isfile(abs_path):
            return Response(status=404, text="Not found")
        filename = os.path.basename(abs_path)
        mime = mimetypes.guess_type(abs_path)[0] or "application/octet-stream"
        with open(abs_path, "rb") as fh:  # noqa: ASYNC230 — small local file
            content = fh.read()
        return Response(
            body=content,
            content_type=mime,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return _handle


def resolve_requested_vtk_file(
    data_directory: str, filename: str, *, allow_scene=False
) -> str:
    """Resolve a VTK file only inside the visualizer's configured data directory."""
    root = os.path.realpath(os.path.abspath(data_directory))
    file_value = (filename or "").strip()
    if not file_value or os.path.isabs(file_value):
        raise ValueError("file must be relative to the data directory")

    candidate = os.path.realpath(os.path.join(root, file_value))
    try:
        inside_root = os.path.commonpath((root, candidate)) == root
    except ValueError:
        inside_root = False
    if not inside_root:
        raise PermissionError("file must remain inside the data directory")
    extensions = (
        (*SUPPORTED_VTK_EXTENSIONS, ".pvsm")
        if allow_scene
        else SUPPORTED_VTK_EXTENSIONS
    )
    if not candidate.lower().endswith(extensions):
        raise ValueError("unsupported VTK file extension")
    if not os.path.isfile(candidate):
        raise FileNotFoundError(candidate)
    return candidate


def make_open_file_handler(
    data_directory: str,
    state,
    *,
    load_file=None,
    trusted_pvsm_directory=None,
    load_native_scene=None,
):
    """Open a VTK dataset or restore a supported ParaView scene."""

    async def _handle(request):
        from aiohttp import web

        scene = False
        # `working_directory` is ignored: callers name the shared folder by
        # their own mount path, which differs from this container's.
        try:
            selected_file = resolve_requested_vtk_file(
                data_directory,
                request.rel_url.query.get("file", ""),
                allow_scene=load_native_scene is not None,
            )
            scene = selected_file.lower().endswith(".pvsm")
            if scene:
                if trusted_pvsm_directory is None:
                    raise PermissionError(
                        "Opening ParaView states requires --trusted-pvsm-directory"
                    )
                if not Path(selected_file).is_relative_to(trusted_pvsm_directory):
                    raise PermissionError(
                        "This ParaView state is outside the configured scene directory"
                    )
                with relocated_state(selected_file, data_directory) as filename:
                    load_native_scene(filename)
        except PermissionError as exc:
            return web.Response(status=403, text=str(exc))
        except FileNotFoundError as exc:
            return web.Response(
                status=404, text=str(exc) if scene else "Visualization file not found"
            )
        except (ValueError, RuntimeError) as exc:
            return web.Response(status=400, text=str(exc))

        if not scene:
            if load_file is None:
                state.selected_file = selected_file
            else:
                try:
                    # Deep links run outside the Trame client event loop.
                    with state.suppress_change_listeners("selected_file"), state:
                        load_file(selected_file)
                        state.selected_file = selected_file
                except Exception:
                    LOGGER.exception("Could not load VTK file from deep link")
                    return web.Response(status=422, text="Could not load VTK file")
        prefix = request.path.rsplit("/api/open", 1)[0]
        return web.HTTPFound(prefix or "/")

    return _handle
