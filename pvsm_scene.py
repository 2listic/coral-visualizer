"""Import the portable, single-dataset ParaView scenes used by the mesh example."""

from math import isfinite
from pathlib import Path
from xml.etree import ElementTree

from constants import ARRAY_SOLID, CELL_PREFIX, POINT_PREFIX


def _values(proxy, name):
    return [
        element.get("value", "")
        for element in proxy.findall(f"./Property[@name='{name}']/Element")
    ]


def _one(items, description):
    if len(items) != 1:
        raise ValueError(f"Expected one {description} in the ParaView scene")
    return items[0]


def _dataset(reference, scene, root):
    saved = Path(reference)
    for candidate in (scene.parent / saved, scene.parent / saved.name):
        resolved = candidate.resolve()
        if (
            resolved.is_relative_to(root)
            and resolved.suffix.lower() == ".vtk"
            and resolved.is_file()
        ):
            return resolved
    raise FileNotFoundError(
        f"Scene dataset {saved.name} is unavailable in the data directory"
    )


def read_pvsm_scene(filename, data_directory):
    """Build the viewer's state from a VTK reader, a render view and its display."""
    root = Path(data_directory).resolve()
    scene = Path(filename).resolve()
    if not scene.is_relative_to(root):
        raise PermissionError("Scene must remain inside the data directory")
    with scene.open("rb") as stream:
        contents = stream.read(8 * 1024 * 1024 + 1)
    if len(contents) > 8 * 1024 * 1024:
        raise ValueError("ParaView scene exceeds 8 MiB")
    try:
        document = ElementTree.fromstring(contents)
    except ElementTree.ParseError as error:
        raise ValueError("Invalid ParaView state XML") from error
    state = (
        document
        if document.tag == "ServerManagerState"
        else document.find("ServerManagerState")
    )
    if state is None:
        raise ValueError("Missing ParaView server-manager state")

    source_key = _one(
        state.findall("./ProxyCollection[@name='sources']/Item"), "pipeline source"
    ).get("id")
    source = _one(
        [item for item in state.findall("Proxy") if item.get("id") == source_key],
        "source proxy",
    )
    if source.get("type") != "LegacyVTKFileReader":
        raise ValueError("This importer supports a single legacy VTK dataset")
    dataset = _dataset(
        _one(_values(source, "FileNames"), "dataset filename"), scene, root
    )
    view = _one(
        state.findall("./Proxy[@group='views'][@type='RenderView']"), "render view"
    )
    visible = [
        proxy
        for proxy in state.findall("./Proxy[@group='representations']")
        if _values(proxy, "Visibility") == ["1"]
        and any(
            item.get("value") == source_key
            for item in proxy.findall("./Property[@name='Input']/Proxy")
        )
    ]
    display = _one(visible, "visible dataset representation")
    representation = _one(_values(display, "Representation"), "representation")
    color = _values(display, "ColorArrayName")
    selected = ARRAY_SOLID
    if len(color) == 5 and color[4]:
        prefixes = {"0": POINT_PREFIX, "1": CELL_PREFIX}
        if color[3] not in prefixes:
            raise ValueError("Unsupported ParaView color array association")
        selected = prefixes[color[3]] + color[4]

    camera = {}
    for prop in (
        "CameraPosition",
        "CameraFocalPoint",
        "CameraViewUp",
        "CenterOfRotation",
        "CameraParallelScale",
    ):
        values = _values(view, prop)
        if values:
            try:
                vector = [float(value) for value in values]
            except ValueError as error:
                raise ValueError(f"Invalid {prop} in the ParaView scene") from error
            size = 1 if prop == "CameraParallelScale" else 3
            if len(vector) != size or not all(isfinite(value) for value in vector):
                raise ValueError(f"Invalid {prop} in the ParaView scene")
            camera[prop] = vector[0] if size == 1 else vector
    return {
        "nodes": [
            {
                "id": "dataset",
                "kind": "source",
                "filename": str(dataset),
                "representation": representation,
                "selected_array": selected,
            }
        ],
        "active_node_id": "dataset",
        "camera": camera,
    }
