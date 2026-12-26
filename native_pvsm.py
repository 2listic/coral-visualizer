"""Prepare trusted ParaView states for loading in the shared-data mount."""

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree


def _resolve_reader_file(reference, scene_directory, data_directory):
    saved = Path(reference)
    candidates = [scene_directory / saved]
    if saved.is_absolute():
        candidates.append(scene_directory / saved.name)
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved.is_relative_to(data_directory) and resolved.is_file():
            return resolved
    raise FileNotFoundError(
        f"Dataset {saved.name} is unavailable for the ParaView scene"
    )


@contextmanager
def relocated_state(filename, data_directory):
    """Relocate registered file readers while preserving all ParaView proxies."""
    scene = Path(filename).resolve()
    root = Path(data_directory).resolve()
    try:
        document = ElementTree.parse(scene)
    except ElementTree.ParseError as error:
        raise ValueError("Invalid ParaView state XML") from error
    wrapper = document.getroot()
    state = (
        wrapper
        if wrapper.tag == "ServerManagerState"
        else wrapper.find("ServerManagerState")
    )
    if state is None:
        raise ValueError("Missing ParaView server-manager state")

    views = state.findall("./Proxy[@group='views'][@type='RenderView']")
    if len(views) != 1:
        raise ValueError("The Coral viewport supports one saved ParaView render view")
    source_ids = {
        item.get("id")
        for item in state.findall("./ProxyCollection[@name='sources']/Item")
    }
    for proxy in state.findall("./Proxy"):
        if proxy.get("id") not in source_ids:
            continue
        for prop in proxy.findall("./Property"):
            if not (prop.get("name") or "").endswith(("FileName", "FileNames")):
                continue
            for entry in prop.findall("Element[@value]"):
                reference = entry.get("value")
                if reference:
                    entry.set(
                        "value",
                        str(_resolve_reader_file(reference, scene.parent, root)),
                    )

    with TemporaryDirectory(prefix="coral-pvsm-") as directory:
        relocated = Path(directory) / scene.name
        document.write(relocated, encoding="utf-8", xml_declaration=True)
        yield relocated
