"""
@package datacatalog::tree

@brief Data catalog tree classes

Classes:
 - datacatalog::NameEntryDialog
 - datacatalog::DataCatalogNode
 - datacatalog::DataCatalogTree

SPDX-FileCopyrightText: 2014-2018 Tereza Fiedlerova
SPDX-FileCopyrightText: GRASS Development Team
SPDX-License-Identifier: GPL-2.0-or-later

@author Tereza Fiedlerova
@author Anna Petrasova (kratochanna gmail com)
@author Linda Kladivova (l.kladivova@seznam.cz)
"""

import os
import re
import copy
from multiprocessing import Process, Queue
from pathlib import Path
import importlib.util

import wx

from core.gcmd import RunCommand, GError, GMessage
from core.utils import GetListOfLocations
from core.debug import Debug
from core.gthread import gThread
from core.watchdog import (
    EVT_UPDATE_MAPSET,
    EVT_CURRENT_MAPSET_CHANGED,
    MapsetWatchdog,
    watchdog_used,
)
from gui_core.dialogs import TextEntryDialog
from core.giface import StandaloneGrassInterface
from core.treemodel import TreeModel, DictFilterNode
from grass.script.utils import naturally_sort
from gui_core.treeview import TreeView
from gui_core.wrap import Menu
from gui_core.forms import GUI
from datacatalog.dialogs import CatalogReprojectionDialog
from icons.icon import MetaIcon
from core.settings import UserSettings
from startup.guiutils import (
    create_mapset_interactively,
    create_location_interactively,
    rename_mapset_interactively,
    rename_location_interactively,
    delete_mapsets_interactively,
    delete_locations_interactively,
    download_location_interactively,
    delete_grassdb_interactively,
    can_switch_mapset_interactive,
    switch_mapset_interactively,
    get_reason_mapset_not_removable,
    get_reasons_location_not_removable,
    get_mapset_name_invalid_reason,
    get_location_name_invalid_reason,
)
from grass.grassdb.manage import rename_mapset, rename_location

from grass.pydispatch.signal import Signal

import grass.script as gs
from grass.script import gisenv
from grass.tools import Tools, ToolError
from grass.grassdb.data import map_exists, stds_exists
from grass.grassdb.checks import (
    get_mapset_owner,
    is_mapset_locked,
    is_different_mapset_owner,
    is_first_time_user,
)
from grass.exceptions import CalledModuleError

STDS_TYPES = {"strds", "stvds", "str3ds"}
STDS_TO_MAP_TYPE = {"strds": "raster", "stvds": "vector", "str3ds": "raster_3d"}

HAS_MATPLOTLIB = importlib.util.find_spec("matplotlib") is not None


def getLocationTree(gisdbase, location, queue, mapsets=None, lazy=False):
    """Creates a dictionary containing mapsets, temporal datasets, data elements,
    and layers for a given location.

    Returns a tuple with the dictionary and an error message (or None if successful).
    """
    tmp_gisrc_file, env = gs.create_environment(gisdbase, location, "PERMANENT")
    env["GRASS_SKIP_MAPSET_OWNER_CHECK"] = "1"

    maps_dict = {}
    elements = ["raster", "raster_3d", "vector"]
    try:
        if not mapsets:
            mapsets = gs.read_command(
                "g.mapsets", flags="l", separator="comma", quiet=True, env=env
            ).strip()
    except CalledModuleError:
        queue.put(
            (
                maps_dict,
                _("Failed to read mapsets from project <{l}>.").format(l=location),
            )
        )
        gs.try_remove(tmp_gisrc_file)
        return
    else:
        mapsets = mapsets.split(",")
        Debug.msg(4, "Project <{0}>: {1} mapsets found".format(location, len(mapsets)))
        for each in mapsets:
            maps_dict[each] = []
    if lazy:
        queue.put((maps_dict, None))
        return
    try:
        maplist = gs.read_command(
            "g.list",
            flags="mt",
            type=elements,
            mapset=",".join(mapsets),
            quiet=True,
            env=env,
        ).strip()
    except CalledModuleError:
        queue.put(
            (
                maps_dict,
                _("Failed to read maps from project <{l}>.").format(l=location),
            )
        )
        gs.try_remove(tmp_gisrc_file)
        return
    else:
        # fill dictionary
        listOfMaps = maplist.splitlines()
        Debug.msg(4, "Project <{0}>: {1} maps found".format(location, len(listOfMaps)))
        for each in listOfMaps:
            ltype, wholename = each.split("/")
            name, mapset = wholename.split("@", maxsplit=1)
            maps_dict[mapset].append({"name": name, "type": ltype})

    try:
        conns = (
            Tools(env=env)
            .t_connect(flags="p", format="json", mapset=",".join(mapsets), quiet=True)
            .json
        )
        tgis_mapsets = ",".join(c["mapset"] for c in conns if c.get("driver"))

        if tgis_mapsets:
            try:
                import grass.temporal as tgis
            except ImportError as error:
                # PyGRASS (ctypes) is the likely cause
                queue.put(
                    (
                        maps_dict,
                        _(
                            "Unable to import the temporal framework: {e}\n"
                            "Space time datasets will not be listed"
                        ).format(e=error),
                    )
                )
                gs.try_remove(tmp_gisrc_file)
                return

            # grass.temporal takes the session from os.environ, so the temporary
            # gisrc has to go there. This may be removed later when we have the
            # option of passing env to tgis.init().
            old_env = os.environ.copy()

            try:
                os.environ.update(env)
                tgis.init(raise_fatal_error=True, skip_db_init=True)

                dbif = tgis.SQLDatabaseInterfaceConnection(mapsets=tgis_mapsets)
                dbif.connect()
                try:
                    stds_by_mapset = tgis.tlist_grouped(
                        "stds", group_type=True, dbif=dbif
                    )
                    reg_maps = tgis.registered_maps_grouped(dbif=dbif)
                finally:
                    dbif.close()
            finally:
                os.environ.clear()
                os.environ.update(old_env)

            for mapset, stds_by_type in stds_by_mapset.items():
                if mapset not in maps_dict:
                    continue
                maps_dict[mapset].extend(
                    {
                        "name": name,
                        "type": stds_type,
                        "registered_maps": reg_maps.get(stds_type, {}).get(
                            f"{name}@{mapset}", []
                        ),
                    }
                    for stds_type, names in stds_by_type.items()
                    for name in names
                )
    except Exception as error:
        queue.put(
            (
                maps_dict,
                _("Failed to read temporal datasets from project <{l}>: {e}").format(
                    l=location, e=error
                ),
            )
        )
        gs.try_remove(tmp_gisrc_file)
        return

    queue.put((maps_dict, None))
    gs.try_remove(tmp_gisrc_file)


class NameEntryDialog(TextEntryDialog):
    def __init__(self, element, mapset, env, pending=(), **kwargs):
        """
        :param pending: names of maps reprojected to the mapset by
                        the same paste, which cannot be chosen
        """
        TextEntryDialog.__init__(self, **kwargs)
        self._element = element
        self._mapset = mapset
        self._env = env
        self._pending = pending
        id_OK = self.GetAffirmativeId()
        self.Bind(wx.EVT_BUTTON, self.OnOK, self.FindWindowById(id_OK))

    def OnOK(self, event):
        new = self.GetValue()
        if not new:
            return
        if new in self._pending:
            dlg = wx.MessageDialog(
                self,
                message=_(
                    "The name <{name}> is already used by another map pasted to "
                    "mapset <{mapset}>. Please choose another name."
                ).format(name=new, mapset=self._mapset),
                caption=_("Error"),
                style=wx.OK | wx.ICON_ERROR,
            )
            dlg.ShowModal()
            dlg.Destroy()
            return
        exists = False
        if self._element in STDS_TYPES:
            exists = stds_exists(new, self._element, env=self._env, mapset=self._mapset)
        else:
            exists = map_exists(new, self._element, env=self._env, mapset=self._mapset)

        if exists:
            if self._element in STDS_TYPES:
                dlg = wx.MessageDialog(
                    self,
                    message=_(
                        "Space time dataset of type {elem} <{name}> already exists "
                        "in mapset <{mapset}>."
                    ).format(elem=self._element, name=new, mapset=self._mapset),
                    caption=_("Error"),
                    style=wx.OK | wx.ICON_ERROR,
                )
                dlg.ShowModal()
                dlg.Destroy()
                return
            dlg = wx.MessageDialog(
                self,
                message=_(
                    "Map of type {elem} <{name}> already exists in mapset <{mapset}>. "
                    "Do you want to overwrite it?"
                ).format(elem=self._element, name=new, mapset=self._mapset),
                caption=_("Overwrite?"),
                style=wx.YES_NO,
            )
            if dlg.ShowModal() == wx.ID_YES:
                dlg.Destroy()
                self._env["GRASS_OVERWRITE"] = "1"
                self.EndModal(wx.ID_OK)
            else:
                dlg.Destroy()
                return
        else:
            self.EndModal(wx.ID_OK)


class DataCatalogNode(DictFilterNode):
    """Node representing item in datacatalog."""

    def __init__(self, data=None):
        super().__init__(data=data)

    @staticmethod
    def _shorten_path(path, max_parts=4):
        sep = "\\" if "\\" in path else "/"

        parts = [p for p in path.split(sep) if p]

        if len(parts) <= max_parts:
            return path

        head = [parts[0]]
        tail = parts[-(max_parts - 1) :]
        shortened_parts = head + ["…"] + tail

        result = sep.join(shortened_parts)
        if path.startswith(sep):
            result = sep + result

        return result

    @property
    def label(self):
        data = self.data

        if data["type"] == "grassdb":
            path = data["name"]
            grassdbs = UserSettings.Get(group="datacatalog", key="grassdbs") or {}
            items = grassdbs.get("items", [])
            for item in items:
                if item["path"] == path and item["label"]:
                    return item["label"]
            return self._shorten_path(path, max_parts=4)

        if data["type"] == "mapset":
            owner = data["owner"] or _("name unknown")
            if data["current"]:
                return _("{name}  (current)").format(**data)
            if data["is_different_owner"] and data["lock"]:
                return _("{name}  (in use, owner: {owner})").format(
                    name=data["name"], owner=owner
                )
            if data["lock"]:
                return _("{name}  (in use)").format(**data)
            if data["is_different_owner"]:
                return _("{name}  (owner: {owner})").format(
                    name=data["name"], owner=owner
                )

        return _("{name}").format(**data)


class DataCatalogTreeModel(TreeModel):
    """Tree model listing space time datasets before the individual maps."""

    def SortChildren(self, node):
        """Sort children naturally, space time datasets first

        Natural sort compares the key as text, so the group a node belongs to
        is expressed as a numeric prefix rather than as a separate sort field.
        """
        if node.children:

            def sort_key(child):
                group = "0" if child.data.get("type") in STDS_TYPES else "1"
                return f"{group}_{child.label}"

            naturally_sort(node.children, key=sort_key)


class DataCatalogTree(TreeView):
    """Tree structure visualizing and managing grass database.
    Uses virtual tree and model defined in core/treemodel.py.

    When changes to data are initiated from inside, the model
    and the tree are not changed directly, rather a grassdbChanged
    signal needs to be emitted and the handler of the signal
    takes care of the refresh. At the same time, watchdog (if installed)
    monitors changes in current mapset and refreshes the tree.
    """

    def __init__(
        self,
        parent,
        model=None,
        giface=None,
        style=wx.TR_HIDE_ROOT
        | wx.TR_EDIT_LABELS
        | wx.TR_LINES_AT_ROOT
        | wx.TR_HAS_BUTTONS
        | wx.TR_FULL_ROW_HIGHLIGHT
        | wx.TR_MULTIPLE,
    ):
        """Location Map Tree constructor."""
        self._model = DataCatalogTreeModel(DataCatalogNode)
        self._orig_model = self._model
        super().__init__(parent=parent, model=self._model, id=wx.ID_ANY, style=style)

        self._giface = giface
        self.tools = Tools()

        self.showNotification = Signal("Tree.showNotification")
        self.showImportDataInfo = Signal("Tree.showImportDataInfo")
        self.loadingDone = Signal("Tree.loadingDone")
        self.parent = parent
        self.contextMenu.connect(self.OnRightClick)
        self.itemActivated.connect(self.OnDoubleClick)
        self._giface.currentMapsetChanged.connect(self.UpdateAfterMapsetChanged)
        self._giface.grassdbChanged.connect(self._updateAfterGrassdbChanged)
        self._iconTypes = [
            "grassdb",
            "location",
            "mapset",
            "strds",
            "stvds",
            "str3ds",
            "raster",
            "vector",
            "raster_3d",
        ]
        self._initImages()
        self.thread = gThread()

        self._resetSelectVariables()
        self._resetCopyVariables()
        self.current_grassdb_node = None
        self.current_location_node = None
        self.current_mapset_node = None
        self.UpdateCurrentDbLocationMapsetNode()
        self._lastWatchdogUpdate = gs.clock()
        self._updateMapsetWhenIdle = None
        self._watchingMapsetEnabled = False

        #  mapset watchdog
        self._mapset_watchdog = MapsetWatchdog(
            elements_dirs=(
                ("raster", "cell"),
                ("vector", "vector"),
                ("raster_3d", "grid3"),
            ),
            evt_handler=self,
            giface=self._giface,
        )
        # Get databases from settings
        # add current to settings if it's not included
        self.grassdatabases = self._getValidSavedGrassDBs()
        currentDB = gisenv()["GISDBASE"]
        if currentDB not in self.grassdatabases:
            self.grassdatabases.append(currentDB)
            self._saveGrassDBs()

        # Onetime upgrade of grassdbs settings from old format to new format
        items = (UserSettings.Get(group="datacatalog", key="grassdbs") or {}).get(
            "items", []
        )
        if self.grassdatabases != [item["path"] for item in items]:
            self._saveGrassDBs()

        self.beginDrag = Signal("DataCatalogTree.beginDrag")
        self.endDrag = Signal("DataCatalogTree.endDrag")
        self.startEdit = Signal("DataCatalogTree.startEdit")
        self.endEdit = Signal("DataCatalogTree.endEdit")

        self.Bind(
            wx.EVT_TREE_BEGIN_DRAG,
            lambda evt: self._emitSignal(evt.GetItem(), self.beginDrag, event=evt),
        )
        self.Bind(
            wx.EVT_TREE_END_DRAG,
            lambda evt: self._emitSignal(evt.GetItem(), self.endDrag, event=evt),
        )
        self.beginDrag.connect(self.OnBeginDrag)
        self.endDrag.connect(self.OnEndDrag)

        self.Bind(
            wx.EVT_TREE_BEGIN_LABEL_EDIT,
            lambda evt: self._emitSignal(evt.GetItem(), self.startEdit, event=evt),
        )
        self.Bind(
            wx.EVT_TREE_END_LABEL_EDIT,
            lambda evt: self._emitSignal(evt.GetItem(), self.endEdit, event=evt),
        )
        self.startEdit.connect(self.OnStartEditLabel)
        self.endEdit.connect(self.OnEditLabel)

        self._hoveredDb = False
        self.Bind(wx.EVT_MOTION, self.OnMotion)

        self.Bind(wx.EVT_KEY_UP, self.OnKeyUp)

        self.EnableWatchingMapset()

    def _resetSelectVariables(self):
        """Reset variables related to item selection."""
        self.selected_grassdb = []
        self.selected_layer = []
        self.selected_stds = []
        self.selected_stds_map = []
        self.selected_mapset = []
        self.selected_location = []
        self.mixed = False

    def _resetCopyVariables(self):
        """Reset copy related variables."""
        self.copy_mode = False
        self.copy_layer = None
        self.copy_mapset = None
        self.copy_location = None
        self.copy_grassdb = None

    def _useLazyLoading(self):
        settings = UserSettings.Get(group="datacatalog")
        # workaround defining new settings in datacatalog group
        # force writing new settings in the wx.json file during start
        # can be removed later on
        if "lazyLoading" not in settings:
            lazySettings = UserSettings.Get(
                group="datacatalog", key="lazyLoading", settings_type="default"
            )
            # update local settings
            for subkey, value in lazySettings.items():
                UserSettings.Append(
                    UserSettings.userSettings,
                    group="datacatalog",
                    key="lazyLoading",
                    subkey=subkey,
                    value=value,
                    overwrite=False,
                )
            # update settings file
            jsonSettings = {}
            UserSettings.ReadSettingsFile(settings=jsonSettings)
            jsonSettings["datacatalog"]["lazyLoading"] = lazySettings
            UserSettings.SaveToFile(jsonSettings)
        return UserSettings.Get(
            group="datacatalog", key="lazyLoading", subkey="enabled"
        )

    def _getValidSavedGrassDBs(self):
        """Returns list of GRASS databases from settings.

        Returns only existing directories. Reads from new 'items' format,
        falls back to legacy 'listAsString' if items doesn't exist.
        """
        grassdbs = UserSettings.Get(group="datacatalog", key="grassdbs") or {}
        items = grassdbs.get("items")
        if items:
            # Extract paths from items list
            dbs = [item["path"] for item in items]
        else:
            # Fallback to OLD format
            list_as_string = UserSettings.Get(
                group="datacatalog", key="grassdbs", subkey="listAsString"
            )
            dbs = list_as_string.split(",") if list_as_string else []
        return [db for db in dbs if Path(db).is_dir()]

    def _saveGrassDBs(self):
        """Save current grass dbs in tree to settings using 'items' format.

        Preserves existing labels when saving.
        """
        grassdbs = UserSettings.Get(group="datacatalog", key="grassdbs") or {}

        existing_items = grassdbs.get("items", [])
        label_map = {
            item["path"]: item["label"]
            for item in existing_items
            if isinstance(item, dict)
        }

        items = []
        for db in self.grassdatabases:
            items.append({"path": db, "label": label_map.get(db)})

        grassdbs["items"] = items

        UserSettings.Set(group="datacatalog", key="grassdbs", value=grassdbs)

        grassdbSettings = {}
        UserSettings.ReadSettingsFile(settings=grassdbSettings)

        if "datacatalog" not in grassdbSettings:
            grassdbSettings["datacatalog"] = UserSettings.Get(group="datacatalog") or {}

        grassdbSettings["datacatalog"]["grassdbs"] = UserSettings.Get(
            group="datacatalog", key="grassdbs"
        )

        UserSettings.SaveToFile(grassdbSettings)

    def _reloadMapsetNode(self, mapset_node):
        """Recursively reload the model of a specific mapset node"""
        if mapset_node.children:
            del mapset_node.children[:]

        q = Queue()
        p = Process(
            target=getLocationTree,
            args=(
                mapset_node.parent.parent.data["name"],
                mapset_node.parent.data["name"],
                q,
                mapset_node.data["name"],
            ),
        )
        p.start()
        maps, error = q.get()
        self._populateMapsetItem(mapset_node, maps[mapset_node.data["name"]])
        self._orig_model = copy.deepcopy(self._model)
        return error

    def _reloadLocationNode(self, location_node):
        """Recursively reload the model of a specific location node"""
        if location_node.children:
            del location_node.children[:]

        q = Queue()
        p = Process(
            target=getLocationTree,
            args=(
                location_node.parent.data["name"],
                location_node.data["name"],
                q,
                None,
            ),
        )
        p.start()
        maps, error = q.get()

        for mapset in maps:
            mapset_path = os.path.join(
                location_node.parent.data["name"], location_node.data["name"], mapset
            )

            mapset_node = self._model.AppendNode(
                parent=location_node,
                data={
                    "type": "mapset",
                    "name": mapset,
                    "current": False,
                    "lock": is_mapset_locked(mapset_path),
                    "is_different_owner": is_different_mapset_owner(mapset_path),
                    "owner": get_mapset_owner(mapset_path),
                },
            )
            self._populateMapsetItem(mapset_node, maps[mapset])
        self._model.SortChildren(location_node)
        self._orig_model = copy.deepcopy(self._model)
        return error

    def _lazyReloadGrassDBNode(self, grassdb_node):
        genv = gisenv()
        if grassdb_node.children:
            del grassdb_node.children[:]
        all_location_nodes = []
        errors = []
        current_mapset_node = None
        locations = GetListOfLocations(grassdb_node.data["name"])
        for location in locations:
            loc_node = self._model.AppendNode(
                parent=grassdb_node, data={"type": "location", "name": location}
            )
            all_location_nodes.append(loc_node)
            q = Queue()
            getLocationTree(grassdb_node.data["name"], location, q, lazy=True)
            maps, error = q.get()
            if error:
                errors.append(error)
            for key in sorted(maps.keys()):
                mapset_path = os.path.join(
                    loc_node.parent.data["name"], loc_node.data["name"], key
                )
                mapset_node = self._model.AppendNode(
                    parent=loc_node,
                    data={
                        "type": "mapset",
                        "name": key,
                        "lock": is_mapset_locked(mapset_path),
                        "current": False,
                        "is_different_owner": is_different_mapset_owner(mapset_path),
                        "owner": get_mapset_owner(mapset_path),
                    },
                )
                if (
                    grassdb_node.data["name"] == genv["GISDBASE"]
                    and location == genv["LOCATION_NAME"]
                    and key == genv["MAPSET"]
                ):
                    current_mapset_node = mapset_node
        if current_mapset_node:
            self._reloadMapsetNode(current_mapset_node)
        for node in all_location_nodes:
            self._model.SortChildren(node)
        self._model.SortChildren(grassdb_node)
        self._orig_model = copy.deepcopy(self._model)
        return errors

    def _reloadGrassDBNode(self, grassdb_node):
        """Recursively reload the model of a specific grassdb node.
        Runs reloading locations in parallel."""
        if grassdb_node.children:
            del grassdb_node.children[:]
        locations = GetListOfLocations(grassdb_node.data["name"])

        loc_count = proc_count = 0
        queue_list = []
        proc_list = []
        loc_list = []
        nprocs = gs.resolve_nprocs(-1)

        results = {}
        errors = []
        location_nodes = []
        all_location_nodes = []
        nlocations = len(locations)
        for location in locations:
            results[location] = {}
            varloc = self._model.AppendNode(
                parent=grassdb_node, data={"type": "location", "name": location}
            )
            location_nodes.append(varloc)
            all_location_nodes.append(varloc)
            loc_count += 1

            Debug.msg(
                3,
                "Scanning project <{0}> ({1}/{2})".format(
                    location, loc_count, nlocations
                ),
            )

            q = Queue()
            p = Process(
                target=getLocationTree, args=(grassdb_node.data["name"], location, q)
            )
            p.start()

            queue_list.append(q)
            proc_list.append(p)
            loc_list.append(location)

            proc_count += 1
            # Wait for all running processes
            if proc_count == nprocs or loc_count == nlocations:
                Debug.msg(4, "Process subresults")
                for i in range(len(loc_list)):
                    maps, error = queue_list[i].get()
                    proc_list[i].join()
                    if error:
                        errors.append(error)

                    for key in sorted(maps.keys()):
                        mapset_path = os.path.join(
                            location_nodes[i].parent.data["name"],
                            location_nodes[i].data["name"],
                            key,
                        )
                        mapset_node = self._model.AppendNode(
                            parent=location_nodes[i],
                            data={
                                "type": "mapset",
                                "name": key,
                                "lock": is_mapset_locked(mapset_path),
                                "current": False,
                                "is_different_owner": is_different_mapset_owner(
                                    mapset_path
                                ),
                                "owner": get_mapset_owner(mapset_path),
                            },
                        )
                        self._populateMapsetItem(mapset_node, maps[key])

                proc_count = 0
                proc_list = []
                queue_list = []
                loc_list = []
                location_nodes = []

        for node in all_location_nodes:
            self._model.SortChildren(node)
        self._model.SortChildren(grassdb_node)
        self._orig_model = copy.deepcopy(self._model)
        return errors

    def _reloadTreeItems(self, full=False):
        """Updates grass databases, locations, mapsets and layers in the tree.

        It runs in thread, so it should not directly interact with GUI.
        In case of any errors it returns the errors as a list of strings, otherwise
        None.

        Option full=True forces full reload, full=False will behave based on user
        settings.
        """
        errors = []
        for grassdatabase in self.grassdatabases:
            grassdb_nodes = self._model.SearchNodes(name=grassdatabase, type="grassdb")
            if not grassdb_nodes:
                grassdb_node = self._model.AppendNode(
                    parent=self._model.root,
                    data={"type": "grassdb", "name": grassdatabase},
                )
            else:
                grassdb_node = grassdb_nodes[0]
            if full or not self._useLazyLoading():
                error = self._reloadGrassDBNode(grassdb_node)
            else:
                error = self._lazyReloadGrassDBNode(grassdb_node)
            if error:
                errors += error

        if errors:
            return errors
        return None

    def _onUpdateMapsetWhenIdle(self, event):
        """When idle, check if current mapset should be reloaded
        because there are skipped update events."""
        if self._updateMapsetWhenIdle:
            self._lastWatchdogUpdate = 0
            self._onWatchdogMapsetReload(self._updateMapsetWhenIdle)
            self._updateMapsetWhenIdle = None

    def _onWatchdogMapsetReload(self, event_path):
        """Reload mapset node associated with watchdog event.
        Check if events come to quickly and skip them."""
        time = gs.clock()
        time_diff = time - self._lastWatchdogUpdate
        self._lastWatchdogUpdate = time
        if (time_diff) < 0.5:
            self._updateMapsetWhenIdle = event_path
            self.DisableWatchingMapset()
            return
        mapset_path = os.path.dirname(os.path.dirname(os.path.abspath(event_path)))
        location_path = os.path.dirname(os.path.abspath(mapset_path))
        db = os.path.dirname(os.path.abspath(location_path))
        node = self.GetDbNode(
            grassdb=db,
            location=os.path.basename(location_path),
            mapset=os.path.basename(mapset_path),
        )
        if node:
            self._reloadMapsetNode(node)
            self.RefreshNode(node, recursive=True)

    def UpdateAfterMapsetChanged(self):
        """Wrapper around updating function called
        after mapset was changed, as a handler of signal.
        If watchdog is active, updating is skipped here
        to avoid double updating.
        """
        if not (watchdog_used or self._watchingMapsetEnabled):
            self._updateAfterMapsetChanged()

    def DisableWatchingMapset(self):
        """Disable watching of current mapset folder for changes with watchdog."""
        if not self._watchingMapsetEnabled:
            return
        self._watchingMapsetEnabled = False
        self.Unbind(EVT_UPDATE_MAPSET)
        self.Unbind(wx.EVT_IDLE)
        self.Unbind(EVT_CURRENT_MAPSET_CHANGED)

    def EnableWatchingMapset(self):
        """Enable watching of current mapset folder for changes with watchdog."""
        if self._watchingMapsetEnabled:
            return
        self._watchingMapsetEnabled = True
        self.Bind(
            EVT_UPDATE_MAPSET, lambda evt: self._onWatchdogMapsetReload(evt.src_path)
        )
        self.Bind(wx.EVT_IDLE, self._onUpdateMapsetWhenIdle)
        self.Bind(
            EVT_CURRENT_MAPSET_CHANGED, lambda evt: self._updateAfterMapsetChanged()
        )

    def GetDbNode(
        self, grassdb, location=None, mapset=None, element_name=None, element_type=None
    ):
        """Returns the node representing a database, location, mapset, map, temporal dataset, or None if not found."""
        grassdb_nodes = self._model.SearchNodes(name=grassdb, type="grassdb")
        if grassdb_nodes:
            if not location:
                return grassdb_nodes[0]
            location_nodes = self._model.SearchNodes(
                parent=grassdb_nodes[0], name=location, type="location"
            )
            if location_nodes:
                if not mapset:
                    return location_nodes[0]
                mapset_nodes = self._model.SearchNodes(
                    parent=location_nodes[0], name=mapset, type="mapset"
                )
                if mapset_nodes:
                    if not element_name:
                        return mapset_nodes[0]
                    map_nodes = self._model.SearchNodes(
                        parent=mapset_nodes[0], name=element_name, type=element_type
                    )
                    if map_nodes:
                        return map_nodes[0]
        return None

    def _renameNode(self, node, name):
        """Rename node (map, mapset, location), sort and refresh.
        Should be called after actual renaming of a map, mapset, location."""
        node.data["name"] = name
        self._model.SortChildren(node.parent)
        self.RefreshNode(node.parent, recursive=True)

    def UpdateCurrentDbLocationMapsetNode(self):
        """Update variables storing current mapset/location/grassdb node.
        Updates associated mapset node data ('lock' and 'current').
        """

        def is_current_mapset_node_locked():
            mapset_path = os.path.join(
                self.current_grassdb_node.data["name"],
                self.current_location_node.data["name"],
                self.current_mapset_node.data["name"],
            )
            return is_mapset_locked(mapset_path)

        if self.current_mapset_node:
            self.current_mapset_node.data["current"] = False
            self.current_mapset_node.data["lock"] = is_current_mapset_node_locked()

        (
            self.current_grassdb_node,
            self.current_location_node,
            self.current_mapset_node,
        ) = self.GetCurrentDbLocationMapsetNode()

        if self.current_mapset_node:
            self.current_mapset_node.data["current"] = True
            self.current_mapset_node.data["lock"] = is_current_mapset_node_locked()

    def ReloadTreeItems(self, full=False):
        """Reload dbs, locations, mapsets and layers in the tree."""
        self.busy = wx.BusyCursor()
        if full or not self._useLazyLoading():
            self._quickLoading()
        self.thread.Run(
            callable=self._reloadTreeItems, full=full, ondone=self._loadItemsDone
        )

    def _quickLoading(self):
        """Quick loading of locations to show
        something when loading for the first time"""
        if self._model.root.children:
            return
        gisenv = gs.gisenv()
        for grassdatabase in self.grassdatabases:
            grassdb_node = self._model.AppendNode(
                parent=self._model.root, data={"type": "grassdb", "name": grassdatabase}
            )
            for location in GetListOfLocations(grassdatabase):
                self._model.AppendNode(
                    parent=grassdb_node, data={"type": "location", "name": location}
                )
            self.RefreshItems()
            if grassdatabase == gisenv["GISDBASE"]:
                self.ExpandNode(grassdb_node, recursive=False)

    def _loadItemsDone(self, event):
        Debug.msg(1, "Tree filled")
        del self.busy
        if event.ret is not None:
            self._giface.WriteWarning("\n".join(event.ret))
        self.UpdateCurrentDbLocationMapsetNode()
        self._mapset_watchdog.ScheduleWatchCurrentMapset()
        self.RefreshItems()
        self.ExpandCurrentMapset()
        self.loadingDone.emit()

    def ReloadCurrentMapset(self):
        """Reload current mapset tree only."""
        self.UpdateCurrentDbLocationMapsetNode()
        if (
            not self.current_grassdb_node
            or not self.current_location_node
            or not self.current_mapset_node
        ):
            return

        self._reloadMapsetNode(self.current_mapset_node)
        self.RefreshNode(self.current_mapset_node, recursive=True)

    @staticmethod
    def _mapIdWithoutLayer(map_id):
        """Return the map id as "name@mapset"

        Vector maps registered in a space time dataset by layer have a
        "name:layer@mapset" id, which is not the name of a map, so the
        part after the colon is dropped.
        """
        name, mapset = map_id.split("@", 1)
        return f"{name.split(':', 1)[0]}@{mapset}"

    def _populateMapsetItem(self, mapset_node, data):
        mapset_name = mapset_node.data["name"]
        registered_map_ids = {
            (self._mapIdWithoutLayer(r_map["id"]), STDS_TO_MAP_TYPE[item["type"]])
            for item in data
            if "registered_maps" in item
            for r_map in item["registered_maps"]
        }

        for item in data:
            if (f"{item['name']}@{mapset_name}", item["type"]) in registered_map_ids:
                continue

            registered_maps = item.pop("registered_maps", [])
            node = self._model.AppendNode(parent=mapset_node, data=dict(item))
            if registered_maps:
                child_type = STDS_TO_MAP_TYPE[item["type"]]
                # A vector registered with several layers has one id per
                # layer. Group the ids by map so that each map gets a single
                # node, storing the per-layer ids t.unregister needs.
                registered_ids = {}
                for r_map in registered_maps:
                    registered_ids.setdefault(
                        self._mapIdWithoutLayer(r_map["id"]), []
                    ).append(r_map["id"])
                for map_id, ids in registered_ids.items():
                    self._model.AppendNode(
                        parent=node,
                        data={
                            "type": child_type,
                            "name": map_id.split("@", 1)[0],
                            "map_id": map_id,
                            "registered_ids": ids,
                        },
                    )
        self._model.SortChildren(mapset_node)

    def _unhideMapsInMapset(self, mapset_node, map_ids, map_type):
        """Add maps back to the map list of a mapset after unregistration

        A registered map is listed under the datasets it belongs to instead
        of under the mapset, so it returns to the map list only once no
        dataset of this mapset holds it anymore. Maps of other mapsets are
        listed in their own mapset and are left alone.
        """
        mapset_name = mapset_node.data["name"]
        # A raster and a vector of the same name share an id, so the type is
        # part of the key, as it is when the maps are hidden.
        still_registered = {
            (child.data["map_id"], child.data["type"])
            for node in mapset_node.children
            if node.data["type"] in STDS_TYPES
            for child in node.children
        }
        for map_id in map_ids:
            name, map_mapset = map_id.split("@", 1)
            if map_mapset != mapset_name or (map_id, map_type) in still_registered:
                continue
            self._model.AppendNode(
                parent=mapset_node, data={"type": map_type, "name": name}
            )
        self._model.SortChildren(mapset_node)

    def _initImages(self):
        bmpsize = (16, 16)
        icons = {
            "grassdb": MetaIcon(img="grassdb").GetBitmap(bmpsize),
            "location": MetaIcon(img="location").GetBitmap(bmpsize),
            "mapset": MetaIcon(img="mapset").GetBitmap(bmpsize),
            "strds": MetaIcon(img="strds").GetBitmap(bmpsize),
            "stvds": MetaIcon(img="stvds").GetBitmap(bmpsize),
            "str3ds": MetaIcon(img="str3ds").GetBitmap(bmpsize),
            "raster": MetaIcon(img="raster").GetBitmap(bmpsize),
            "vector": MetaIcon(img="vector").GetBitmap(bmpsize),
            "raster_3d": MetaIcon(img="raster3d").GetBitmap(bmpsize),
        }
        il = wx.ImageList(bmpsize[0], bmpsize[1], mask=False)
        for each in self._iconTypes:
            il.Add(icons[each])
        self.AssignImageList(il)

    def GetControl(self):
        """Returns control itself."""
        return self

    def DefineItems(self, selected):
        """Set selected items."""
        self._resetSelectVariables()
        mixed = []
        for item in selected:
            type = item.data["type"]
            if type in {"raster", "raster_3d", "vector"}:
                if item.parent.data["type"] in STDS_TYPES:
                    self.selected_layer.append(item)
                    self.selected_stds.append(None)
                    self.selected_stds_map.append(item)
                    mixed.append("stds_map")
                else:
                    self.selected_layer.append(item)
                    self.selected_stds.append(None)
                    self.selected_stds_map.append(None)
                    mixed.append("layer")

                parent_node = item.parent
                while parent_node and parent_node.data["type"] != "mapset":
                    parent_node = parent_node.parent

                self.selected_mapset.append(parent_node)
                self.selected_location.append(parent_node.parent)
                self.selected_grassdb.append(parent_node.parent.parent)

            elif type in STDS_TYPES:
                self.selected_layer.append(None)
                self.selected_stds.append(item)
                self.selected_stds_map.append(None)

                self.selected_mapset.append(item.parent)
                self.selected_location.append(item.parent.parent)
                self.selected_grassdb.append(item.parent.parent.parent)
                mixed.append("stds")
            elif type == "mapset":
                self.selected_layer.append(None)
                self.selected_stds.append(None)
                self.selected_stds_map.append(None)
                self.selected_mapset.append(item)
                self.selected_location.append(item.parent)
                self.selected_grassdb.append(item.parent.parent)
                mixed.append("mapset")
            elif type == "location":
                self.selected_layer.append(None)
                self.selected_stds.append(None)
                self.selected_stds_map.append(None)
                self.selected_mapset.append(None)
                self.selected_location.append(item)
                self.selected_grassdb.append(item.parent)
                mixed.append("location")
            elif type == "grassdb":
                self.selected_layer.append(None)
                self.selected_stds.append(None)
                self.selected_stds_map.append(None)
                self.selected_mapset.append(None)
                self.selected_location.append(None)
                self.selected_grassdb.append(item)
                mixed.append("grassdb")
        self.mixed = False
        if len(set(mixed)) > 1:
            self.mixed = True

    def OnSelChanged(self, event):
        self.selected_layer = None

    def OnRightClick(self, node):
        """Display popup menu."""
        self.DefineItems(self.GetSelected())
        if self.mixed:
            self._popupMenuEmpty()
            return

        if not self.selected_layer and not self.selected_stds:
            self._popupMenuEmpty()
        elif self.selected_stds_map[0]:
            self._popupMenuStdsMap()
        elif self.selected_layer[0]:
            self._popupMenuLayer()
        elif self.selected_stds[0] and len(self.selected_stds) == 1:
            self._popupMenuStds()
        elif (
            self.selected_stds[0]
            and len(self.selected_stds) > 1
            and not self.selected_layer[0]
        ):
            self._popupMenuMultipleStds()
        elif self.selected_mapset[0] and len(self.selected_mapset) == 1:
            self._popupMenuMapset()
        elif (
            self.selected_location[0]
            and not self.selected_mapset[0]
            and len(self.selected_location) == 1
        ):
            self._popupMenuLocation()
        elif (
            self.selected_grassdb[0]
            and not self.selected_location[0]
            and len(self.selected_grassdb) == 1
        ):
            self._popupMenuGrassDb()
        elif len(self.selected_grassdb) > 1 and not self.selected_location[0]:
            self._popupMenuMultipleGrassDbs()
        elif len(self.selected_location) > 1 and not self.selected_mapset[0]:
            self._popupMenuMultipleLocations()
        elif len(self.selected_mapset) > 1:
            self._popupMenuMultipleMapsets()
        else:
            self._popupMenuEmpty()

    def OnDoubleClick(self, node):
        """Double click on item/node.

        Display selected layer if node is a map layer otherwise
        expand/collapse node.
        """
        if not isinstance(self._giface, StandaloneGrassInterface):
            self.DefineItems([node])
            selected_layer = self.selected_layer[0]
            selected_mapset = self.selected_mapset[0]
            selected_loc = self.selected_location[0]
            selected_db = self.selected_grassdb[0]

            if selected_layer is not None:
                genv = gisenv()

                # Check if the layer is in different location
                if selected_loc.data["name"] != genv["LOCATION_NAME"]:
                    dlg = wx.MessageDialog(
                        parent=self,
                        message=_(
                            "Map <{map_name}@{map_mapset}> is not in the current "
                            "project. To be able to display it you need to switch to "
                            "<{map_location}> project. Note that if you switch there "
                            "all current Map Displays will be closed.\n\n"
                            "Do you want to switch anyway?"
                        ).format(
                            map_name=selected_layer.data["name"],
                            map_mapset=selected_mapset.data["name"],
                            map_location=selected_loc.data["name"],
                        ),
                        caption=_("Map in a different project"),
                        style=wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
                    )
                    dlg.SetYesNoLabels("S&witch", "C&ancel")
                    if dlg.ShowModal() == wx.ID_YES:
                        if self.SwitchMapset(
                            selected_db.data["name"],
                            selected_loc.data["name"],
                            selected_mapset.data["name"],
                        ):
                            self.DisplayLayer()
                    dlg.Destroy()
                else:
                    self.DisplayLayer()
                    return

        if node.data["type"] == "mapset" and not node.children:
            self._reloadMapsetNode(node)
            self.RefreshNode(node, recursive=True)

        if (
            node.data["type"]
            in {
                "mapset",
                "location",
                "grassdb",
            }
            | STDS_TYPES
        ):
            # expand/collapse location/mapset...
            if self.IsNodeExpanded(node):
                self.CollapseNode(node, recursive=False)
            else:
                self.ExpandNode(node, recursive=False)

    def ExpandCurrentLocation(self):
        """Expand current location"""
        location = gs.gisenv()["LOCATION_NAME"]
        item = self._model.SearchNodes(name=location, type="location")
        if item:
            self.Select(item[0], select=True)
            self.ExpandNode(item[0], recursive=False)
        else:
            Debug.msg(1, "Project <%s> not found" % location)

    def GetCurrentDbLocationMapsetNode(self):
        """Get current mapset node"""
        genv = gisenv()
        gisdbase = genv["GISDBASE"]
        location = genv["LOCATION_NAME"]
        mapset = genv["MAPSET"]

        grassdbItem = self._model.SearchNodes(name=gisdbase, type="grassdb")
        if not grassdbItem:
            return None, None, None

        locationItem = self._model.SearchNodes(
            parent=grassdbItem[0], name=location, type="location"
        )
        if not locationItem:
            return grassdbItem[0], None, None

        mapsetItem = self._model.SearchNodes(
            parent=locationItem[0], name=mapset, type="mapset"
        )
        if not mapsetItem:
            return grassdbItem[0], locationItem[0], None

        return grassdbItem[0], locationItem[0], mapsetItem[0]

    def OnGetItemImage(self, index, which=wx.TreeItemIcon_Normal, column=0):
        """Overridden method to return image for each item."""
        node = self._model.GetNodeByIndex(index)
        try:
            return self._iconTypes.index(node.data["type"])
        except ValueError:
            return 0

    def OnGetItemTextColour(self, index):
        """Overridden method to return colour for each item.
        Used to distinguish lock and ownership on mapsets."""
        node = self._model.GetNodeByIndex(index)
        if node.data["type"] == "mapset":
            if node.data["current"]:
                return wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)
            if node.data["lock"] or node.data["is_different_owner"]:
                return wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        return wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)

    def OnGetItemFont(self, index):
        """Overridden method to return font for each item.
        Used to highlight current db/loc/mapset."""
        node = self._model.GetNodeByIndex(index)
        font = self.GetFont()
        if node.data["type"] in {"grassdb", "location", "mapset"}:
            if node in {
                self.current_grassdb_node,
                self.current_location_node,
                self.current_mapset_node,
            }:
                font.SetWeight(wx.FONTWEIGHT_BOLD)
            else:
                font.SetWeight(wx.FONTWEIGHT_NORMAL)
        return font

    def OnMotion(self, event):
        """Show full path of a database the mouse points at in a tooltip.

        Long paths are shortened and a database can have a user defined label,
        so the full path is often not visible in the tree itself. The tooltip
        is set through CallAfter because the tree control overwrites it with
        the item label while handling the same event, which is what shows up
        when the label does not fit in the window.
        """
        path = None
        item = self.HitTest(event.GetPosition())[0]
        # Databases are the top level items. Checking the parent first avoids
        # looking up the node for every map the mouse passes over.
        if item and self.GetItemParent(item) == self.GetRootItem():
            node = self._model.GetNodeByIndex(self.GetIndexOfItem(item))
            if node.data["type"] == "grassdb":
                path = node.data["name"]
        if path:
            wx.CallAfter(self.SetToolTip, path)
        elif self._hoveredDb:
            wx.CallAfter(self.UnsetToolTip)
        self._hoveredDb = bool(path)
        event.Skip()

    def ExpandCurrentMapset(self, recursive=False):
        """Expand current mapset

        Maps registered in a space time dataset are one level deeper than
        the map list of the mapset and need recursive to be reached.
        """
        if self.current_mapset_node:
            self.Select(self.current_mapset_node, select=True)
            self.ExpandNode(self.current_mapset_node, recursive=recursive)

    def _runCommand(self, prog, **kwargs):
        cmdString = " ".join(gs.make_command(prog, **kwargs))
        ret = RunCommand(prog, parent=self, **kwargs)

        return ret, cmdString

    def OnMoveMap(self, event):
        """Move layer or mapset (just save it temporarily, copying is done by paste)"""
        self.copy_mode = False
        self.copy_layer = self.selected_layer[:]
        self.copy_mapset = self.selected_mapset[:]
        self.copy_location = self.selected_location[:]
        self.copy_grassdb = self.selected_grassdb[:]
        if len(self.copy_layer) > 1:
            label = _("{c} maps marked for moving.").format(c=len(self.selected_layer))
        else:
            label = _("Map <{layer}> marked for moving.").format(
                layer=self.copy_layer[0].data["name"]
            )
        self.showNotification.emit(message=label)

    def OnCopyMap(self, event):
        """Copy layer or mapset (just save it temporarily, copying is done by paste)"""
        self.copy_mode = True
        self.copy_layer = self.selected_layer[:]
        self.copy_mapset = self.selected_mapset[:]
        self.copy_location = self.selected_location[:]
        self.copy_grassdb = self.selected_grassdb[:]
        if len(self.copy_layer) > 1:
            label = _("{c} maps marked for copying.").format(c=len(self.selected_layer))
        else:
            label = _("Map <{layer}> marked for copying.").format(
                layer=self.copy_layer[0].data["name"]
            )
        self.showNotification.emit(message=label)

    def OnRenameMap(self, event):
        """Rename layer with dialog"""
        old_name = self.selected_layer[0].data["name"]
        gisrc, env = gs.create_environment(
            self.selected_grassdb[0].data["name"],
            self.selected_location[0].data["name"],
            self.selected_mapset[0].data["name"],
        )

        new_name = self._getNewMapName(
            _("New name"),
            _("Rename map"),
            old_name,
            env=env,
            mapset=self.selected_mapset[0].data["name"],
            element=self.selected_layer[0].data["type"],
        )
        if new_name:
            self.Rename(old_name, new_name)

    def CreateMapset(self, grassdb_node, location_node):
        """Creates new mapset interactively and adds it to the tree."""
        mapset = create_mapset_interactively(
            self, grassdb_node.data["name"], location_node.data["name"]
        )
        if mapset:
            self._giface.grassdbChanged.emit(
                grassdb=grassdb_node.data["name"],
                location=location_node.data["name"],
                mapset=mapset,
                element="mapset",
                action="new",
            )
            self.SwitchMapset(
                grassdb_node.data["name"],
                location_node.data["name"],
                mapset,
                show_confirmation=True,
            )

    def OnCreateMapset(self, event):
        """Create new mapset"""
        self.CreateMapset(self.selected_grassdb[0], self.selected_location[0])

    def OnCreateStds(self, event):
        """Launch t.create dialog to create a new temporal dataset"""
        GUI(parent=self, giface=self._giface).ParseCommand(cmd=["t.create"])

    def CreateLocation(self, grassdb_node):
        """
        Creates new location interactively and adds it to the tree and switch
        to its new PERMANENT mapset.
        If a user is a first-time user, it shows data import infobar.
        """
        grassdatabase, location, mapset = create_location_interactively(
            self, grassdb_node.data["name"]
        )
        if location:
            self._giface.grassdbChanged.emit(
                grassdb=grassdatabase,
                location=location,
                element="location",
                action="new",
            )

            # switch to PERMANENT mapset in newly created location
            self.SwitchMapset(grassdatabase, location, mapset, show_confirmation=True)

            # show data import infobar for first-time user with proper layout
            if is_first_time_user():
                self.showImportDataInfo.emit()

    def OnCreateLocation(self, event):
        """Create new location"""
        self.CreateLocation(self.selected_grassdb[0])

    def OnRenameMapset(self, event):
        """
        Rename selected mapset
        """
        newmapset = rename_mapset_interactively(
            self,
            self.selected_grassdb[0].data["name"],
            self.selected_location[0].data["name"],
            self.selected_mapset[0].data["name"],
        )
        if newmapset:
            self._giface.grassdbChanged.emit(
                grassdb=self.selected_grassdb[0].data["name"],
                location=self.selected_location[0].data["name"],
                mapset=self.selected_mapset[0].data["name"],
                element="mapset",
                action="rename",
                newname=newmapset,
            )

    def OnRenameStds(self, event):
        """Rename temporal dataset natively using t.rename"""
        old_name = self.selected_stds[0].data["name"]
        stds_type = self.selected_stds[0].data["type"]

        gisrc, env = gs.create_environment(
            self.selected_grassdb[0].data["name"],
            self.selected_location[0].data["name"],
            self.selected_mapset[0].data["name"],
        )

        new_name = self._getNewMapName(
            _("New name"),
            _("Rename dataset"),
            old_name,
            env=env,
            mapset=self.selected_mapset[0].data["name"],
            element=stds_type,
        )

        if new_name:
            label = _("Renaming dataset <{old}> to <{new}>...").format(
                old=old_name, new=new_name
            )
            self.showNotification.emit(message=label)

            renamed, cmd = self._runCommand(
                "t.rename", input=old_name, output=new_name, type=stds_type, env=env
            )

            if renamed == 0:
                self.showNotification.emit(
                    message=_("{cmd} -- completed").format(cmd=cmd)
                )
                self._giface.grassdbChanged.emit(
                    grassdb=self.selected_grassdb[0].data["name"],
                    location=self.selected_location[0].data["name"],
                    mapset=self.selected_mapset[0].data["name"],
                    map=old_name,
                    element=stds_type,
                    newname=new_name,
                    action="rename",
                )
        gs.try_remove(gisrc)

    def OnRenameLocation(self, event):
        """
        Rename selected location
        """
        newlocation = rename_location_interactively(
            self,
            self.selected_grassdb[0].data["name"],
            self.selected_location[0].data["name"],
        )
        if newlocation:
            self._giface.grassdbChanged.emit(
                grassdb=self.selected_grassdb[0].data["name"],
                location=self.selected_location[0].data["name"],
                element="location",
                action="rename",
                newname=newlocation,
            )

    def OnStartEditLabel(self, node, event):
        """Start label editing"""
        self.DefineItems([node])

        # Check selected mapset
        if node.data["type"] == "mapset":
            if get_reason_mapset_not_removable(
                self.selected_grassdb[0].data["name"],
                self.selected_location[0].data["name"],
                self.selected_mapset[0].data["name"],
                check_permanent=True,
            ):
                event.Veto()
        # Check selected location
        elif node.data["type"] == "location":
            if get_reasons_location_not_removable(
                self.selected_grassdb[0].data["name"],
                self.selected_location[0].data["name"],
            ):
                event.Veto()

    def OnEditLabel(self, node, event):
        """End label editing"""
        if event.IsEditCancelled():
            return

        old_name = node.data["name"]
        Debug.msg(1, "End label edit {name}".format(name=old_name))
        new_name = event.GetLabel()

        if node.data["type"] == "grassdb":
            path = node.data["name"]
            newname = event.GetLabel().strip()

            grassdbs = UserSettings.Get(group="datacatalog", key="grassdbs") or {}
            items = grassdbs.get("items", [])

            for item in items:
                if item["path"] == path:
                    item["label"] = newname or None
                    break

            grassdbs["items"] = items
            UserSettings.Set(group="datacatalog", key="grassdbs", value=grassdbs)
            UserSettings.SaveToFile()

            event.Veto()
            self.RefreshNode(node, recursive=False)

        elif node.data["type"] in {"raster", "raster_3d", "vector"}:
            self.Rename(old_name, new_name)

        elif node.data["type"] == "mapset":
            message = get_mapset_name_invalid_reason(
                self.selected_grassdb[0].data["name"],
                self.selected_location[0].data["name"],
                new_name,
            )
            if message:
                GError(
                    parent=self,
                    message=message,
                    caption=_("Cannot rename mapset"),
                    showTraceback=False,
                )
                event.Veto()
                return
            rename_mapset(
                self.selected_grassdb[0].data["name"],
                self.selected_location[0].data["name"],
                self.selected_mapset[0].data["name"],
                new_name,
            )
            self._renameNode(self.selected_mapset[0], new_name)
            label = _(
                "Renaming mapset <{oldmapset}> to <{newmapset}> completed"
            ).format(oldmapset=old_name, newmapset=new_name)
            self.showNotification.emit(message=label)

        elif node.data["type"] == "location":
            message = get_location_name_invalid_reason(
                self.selected_grassdb[0].data["name"], new_name
            )
            if message:
                GError(
                    parent=self,
                    message=message,
                    caption=_("Cannot rename location"),
                    showTraceback=False,
                )
                event.Veto()
                return
            rename_location(
                self.selected_grassdb[0].data["name"],
                self.selected_location[0].data["name"],
                new_name,
            )
            self._renameNode(self.selected_location[0], new_name)
            label = _(
                "Renaming project <{oldlocation}> to <{newlocation}> completed"
            ).format(oldlocation=old_name, newlocation=new_name)
            self.showNotification.emit(message=label)

    def Rename(self, old, new):
        """Rename layer"""
        string = old + "," + new
        gisrc, env = gs.create_environment(
            self.selected_grassdb[0].data["name"],
            self.selected_location[0].data["name"],
            self.selected_mapset[0].data["name"],
        )
        label = _("Renaming map <{name}>...").format(name=string)
        self.showNotification.emit(message=label)
        if self.selected_layer[0].data["type"] == "vector":
            renamed, cmd = self._runCommand("g.rename", vector=string, env=env)
        elif self.selected_layer[0].data["type"] == "raster":
            renamed, cmd = self._runCommand("g.rename", raster=string, env=env)
        else:
            renamed, cmd = self._runCommand("g.rename", raster3d=string, env=env)
        gs.try_remove(gisrc)
        if renamed == 0:
            self.showNotification.emit(message=_("{cmd} -- completed").format(cmd=cmd))
            Debug.msg(1, "LAYER RENAMED TO: " + new)
            self._giface.grassdbChanged.emit(
                grassdb=self.selected_grassdb[0].data["name"],
                location=self.selected_location[0].data["name"],
                mapset=self.selected_mapset[0].data["name"],
                map=old,
                element=self.selected_layer[0].data["type"],
                newname=new,
                action="rename",
            )

    def OnPasteMap(self, event):
        # copying between mapsets of one location
        if not self.copy_layer:
            if self.copy_mode:
                GMessage(_("No map selected for copying."), parent=self)
            else:
                GMessage(_("No map selected for moving."), parent=self)
            return

        pasted = False
        reprojected = set()
        for i in range(len(self.copy_layer)):
            if self._pasteMap(i, reprojected):
                pasted = True
        if pasted:
            self.ExpandNode(self.selected_mapset[0], recursive=False)
            self._resetCopyVariables()

    def _pasteMap(self, i, reprojected):
        """Copy or move the i-th marked map to the selected mapset

        :param reprojected: set of (map type, name) of the maps of
                            this paste which are reprojected to the mapset
        :return: False if the map was skipped, True otherwise
        """
        gisrc, env = gs.create_environment(
            self.selected_grassdb[0].data["name"],
            self.selected_location[0].data["name"],
            self.selected_mapset[0].data["name"],
        )
        gisrc2, env2 = gs.create_environment(
            self.copy_grassdb[i].data["name"],
            self.copy_location[i].data["name"],
            self.copy_mapset[i].data["name"],
        )
        source = os.path.join(
            self.copy_grassdb[i].data["name"],
            self.copy_location[i].data["name"],
            self.copy_mapset[i].data["name"],
        )
        target = os.path.join(
            self.selected_grassdb[0].data["name"],
            self.selected_location[0].data["name"],
            self.selected_mapset[0].data["name"],
        )
        pending = {
            name
            for element, name in reprojected
            if element == self.copy_layer[i].data["type"]
        }
        reprojecting = False
        try:
            new_name = self.copy_layer[i].data["name"]
            if os.path.dirname(source) == os.path.dirname(target):
                # within one mapset
                if source == target:
                    # ignore when just moves map
                    if self.copy_mode is False:
                        return False
                    new_name = self._getNewMapName(
                        _("New name for <{n}>").format(
                            n=self.copy_layer[i].data["name"]
                        ),
                        _("Select new name"),
                        self.copy_layer[i].data["name"],
                        env=env,
                        mapset=self.selected_mapset[0].data["name"],
                        element=self.copy_layer[i].data["type"],
                        pending=pending,
                    )
                    if not new_name:
                        return False
                # within one location, different mapsets
                elif new_name in pending or map_exists(
                    new_name,
                    element=self.copy_layer[i].data["type"],
                    env=env,
                    mapset=self.selected_mapset[0].data["name"],
                ):
                    new_name = self._getNewMapName(
                        _("New name for <{n}>").format(
                            n=self.copy_layer[i].data["name"]
                        ),
                        _("Select new name"),
                        self.copy_layer[i].data["name"],
                        env=env,
                        mapset=self.selected_mapset[0].data["name"],
                        element=self.copy_layer[i].data["type"],
                        pending=pending,
                    )
                    if not new_name:
                        return False

                string = (
                    self.copy_layer[i].data["name"]
                    + "@"
                    + self.copy_mapset[i].data["name"]
                    + ","
                    + new_name
                )
                pasted = 0
                if self.copy_mode:
                    label = _("Copying <{name}>...").format(name=string)
                else:
                    label = _("Moving <{name}>...").format(name=string)
                self.showNotification.emit(message=label)
                if self.copy_layer[i].data["type"] == "vector":
                    pasted, cmd = self._runCommand("g.copy", vector=string, env=env)
                    node = "vector"
                elif self.copy_layer[i].data["type"] == "raster":
                    pasted, cmd = self._runCommand("g.copy", raster=string, env=env)
                    node = "raster"
                else:
                    pasted, cmd = self._runCommand("g.copy", raster_3d=string, env=env)
                    node = "raster_3d"
                if pasted == 0:
                    Debug.msg(1, "COPIED TO: " + new_name)
                    if self.copy_mode:
                        self.showNotification.emit(message=_("Copying completed"))
                    else:
                        # remove old
                        self._removeMapAfterCopy(
                            self.copy_layer[i], self.copy_mapset[i], env2
                        )
                        self.showNotification.emit(message=_("Moving completed"))
                    self._giface.grassdbChanged.emit(
                        grassdb=self.selected_grassdb[0].data["name"],
                        location=self.selected_location[0].data["name"],
                        mapset=self.selected_mapset[0].data["name"],
                        map=new_name,
                        element=node,
                        action="new",
                    )
                else:
                    return False
            else:
                if self.copy_layer[i].data["type"] == "raster_3d":
                    GError(
                        _("Reprojection is not implemented for 3D rasters"), parent=self
                    )
                    return False
                if new_name in pending or map_exists(
                    new_name,
                    element=self.copy_layer[i].data["type"],
                    env=env,
                    mapset=self.selected_mapset[0].data["name"],
                ):
                    new_name = self._getNewMapName(
                        _("New name"),
                        _("Select new name"),
                        self.copy_layer[i].data["name"],
                        env=env,
                        mapset=self.selected_mapset[0].data["name"],
                        element=self.copy_layer[i].data["type"],
                        pending=pending,
                    )
                    if not new_name:
                        return False

                def callback(
                    event,
                    env2=env2,
                    env=env,
                    gisrc2=gisrc2,
                    gisrc=gisrc,
                    cLayer=self.copy_layer[i],
                    cMapset=self.copy_mapset[i],
                    cMode=self.copy_mode,
                    sMapset=self.selected_mapset[0],
                    name=new_name,
                ):
                    self._onDoneReprojection(
                        event,
                        env2,
                        env,
                        gisrc2,
                        gisrc,
                        cLayer,
                        cMapset,
                        cMode,
                        sMapset,
                        name,
                    )

                dlg = CatalogReprojectionDialog(
                    self,
                    self._giface,
                    self.copy_grassdb[i].data["name"],
                    self.copy_location[i].data["name"],
                    self.copy_mapset[i].data["name"],
                    self.copy_layer[i].data["name"],
                    env2,
                    self.selected_grassdb[0].data["name"],
                    self.selected_location[0].data["name"],
                    self.selected_mapset[0].data["name"],
                    new_name,
                    self.copy_layer[i].data["type"],
                    env,
                    callback,
                )
                reprojecting = dlg.ShowModal() == wx.ID_OK
                dlg.Destroy()
                if not reprojecting:
                    return False
                reprojected.add((self.copy_layer[i].data["type"], new_name))
            return True
        finally:
            if not reprojecting:
                gs.try_remove(gisrc)
                gs.try_remove(gisrc2)

    def _onDoneReprojection(
        self, event, iEnv, oEnv, iGisrc, oGisrc, cLayer, cMapset, cMode, sMapset, name
    ):
        if (
            event.returncode == 0
            and not event.aborted
            and map_exists(
                name, element=cLayer.data["type"], env=oEnv, mapset=sMapset.data["name"]
            )
        ):
            self._giface.grassdbChanged.emit(
                grassdb=sMapset.parent.parent.data["name"],
                location=sMapset.parent.data["name"],
                mapset=sMapset.data["name"],
                element=cLayer.data["type"],
                map=name,
                action="new",
            )
            if not cMode and self._canRemoveMap(cLayer, cMapset, iEnv):
                self._removeMapAfterCopy(cLayer, cMapset, iEnv)
        gs.try_remove(iGisrc)
        gs.try_remove(oGisrc)
        self.ExpandNode(sMapset, recursive=False)

    def _canRemoveMap(self, cLayer, cMapset, env):
        """Check that the source map can be removed after its reprojection"""
        if cLayer.data["type"] != "vector":
            return True
        # v.proj exits successfully without creating the map for an empty
        # input, so a map of the same name in the target is not its output.
        source = f"{cLayer.data['name']}@{cMapset.data['name']}"
        try:
            return bool(gs.vector_info_topo(source, env=env)["primitives"])
        except CalledModuleError:
            self._giface.WriteWarning(
                _("Unable to read vector map <{}>, so it was not removed.").format(
                    source
                )
            )
            return False

    def _removeMapAfterCopy(self, cLayer, cMapset, env):
        removed, cmd = self._runCommand(
            "g.remove",
            type=cLayer.data["type"],
            name=cLayer.data["name"],
            flags="f",
            env=env,
        )
        if removed == 0:
            Debug.msg(1, "LAYER " + cLayer.data["name"] + " DELETED")
            self.showNotification.emit(message=_("g.remove completed"))
            self._giface.grassdbChanged.emit(
                grassdb=cMapset.parent.parent.data["name"],
                location=cMapset.parent.data["name"],
                mapset=cMapset.data["name"],
                map=cLayer.data["name"],
                element=cLayer.data["type"],
                action="delete",
            )

    def InsertLayer(self, name, mapset_node, element_name):
        """Insert layer into model and refresh tree"""
        self._model.AppendNode(
            parent=mapset_node, data={"type": element_name, "name": name}
        )
        self._model.SortChildren(mapset_node)
        self.RefreshNode(mapset_node, recursive=True)

    def InsertMapset(self, name, location_node):
        """Insert new mapset into model and refresh tree.
        Assumes mapset is empty."""
        mapset_path = os.path.join(
            location_node.parent.data["name"], location_node.data["name"], name
        )
        mapset_node = self._model.AppendNode(
            parent=location_node,
            data={
                "type": "mapset",
                "name": name,
                "current": False,
                "lock": is_mapset_locked(mapset_path),
                "is_different_owner": is_different_mapset_owner(mapset_path),
                "owner": get_mapset_owner(mapset_path),
            },
        )
        self._model.SortChildren(location_node)
        self.RefreshNode(location_node, recursive=True)
        return mapset_node

    def InsertLocation(self, name, grassdb_node):
        """
        Insert new location into model and refresh tree.
        Check if not already added.
        """
        if not self.GetDbNode(grassdb=grassdb_node.label, location=name):
            location_node = self._model.AppendNode(
                parent=grassdb_node, data={"type": "location", "name": name}
            )
            # reload new location since it has a mapset
            self._reloadLocationNode(location_node)
            self._model.SortChildren(grassdb_node)
            self.RefreshNode(grassdb_node, recursive=True)
            return location_node

    def InsertGrassDb(self, name):
        """
        Insert new grass db into model, update user setting and refresh tree.
        Check if not already added.
        """
        grassdb_node = self._model.SearchNodes(name=name, type="grassdb")
        if not grassdb_node:
            grassdb_node = self._model.AppendNode(
                parent=self._model.root, data={"type": "grassdb", "name": name}
            )
            if self._useLazyLoading():
                self._lazyReloadGrassDBNode(grassdb_node)
            else:
                self._reloadGrassDBNode(grassdb_node)
            self.RefreshItems()

            # Update user's settings
            self.grassdatabases.append(name)
            self._saveGrassDBs()
        return grassdb_node

    def OnDeleteMap(self, event):
        """Delete selected layers/maps"""
        names = [
            "{name}@{mapset}".format(
                name=self.selected_layer[i].data["name"],
                mapset=self.selected_mapset[i].data["name"],
            )
            for i in range(len(self.selected_layer))
        ]

        if len(names) == 1:
            question = _("Do you really want to delete map <{m}>?").format(m=names[0])
        elif len(names) <= 10:
            question = _("Do you really want to delete maps <{m}>?").format(
                m=", ".join(names)
            )
        else:
            question = _("Do you really want to delete {n} maps?").format(n=len(names))

        if self._confirmDialog(question, title=_("Delete map")) != wx.ID_YES:
            return

        if len(names) <= 10:
            label = _("Deleting {name}...").format(name=", ".join(names))
        else:
            label = _("Deleting {n} maps...").format(n=len(names))

        self.showNotification.emit(message=label)
        for i in range(len(self.selected_layer)):
            gisrc, env = gs.create_environment(
                self.selected_grassdb[i].data["name"],
                self.selected_location[i].data["name"],
                self.selected_mapset[i].data["name"],
            )

            removed, cmd = self._runCommand(
                "g.remove",
                flags="f",
                type=self.selected_layer[i].data["type"],
                name=self.selected_layer[i].data["name"],
                env=env,
            )
            gs.try_remove(gisrc)
            if removed == 0:
                self._giface.grassdbChanged.emit(
                    grassdb=self.selected_grassdb[i].data["name"],
                    location=self.selected_location[i].data["name"],
                    mapset=self.selected_mapset[i].data["name"],
                    element=self.selected_layer[i].data["type"],
                    map=self.selected_layer[i].data["name"],
                    action="delete",
                )
                Debug.msg(
                    1, "LAYER " + self.selected_layer[i].data["name"] + " DELETED"
                )

        self.UnselectAll()
        self.showNotification.emit(message=_("g.remove completed"))

    def OnDeleteStds(self, event):
        """Delete selected temporal datasets, keeping their registered maps"""
        self._deleteStds(delete_maps=False)

    def OnDeleteStdsAndMaps(self, event):
        """Delete selected temporal datasets together with their registered maps"""
        self._deleteStds(delete_maps=True)

    def _deleteStds(self, delete_maps):
        """Delete one or multiple temporal datasets using t.remove

        Deleting a dataset always unregisters its maps from it. With
        delete_maps they are removed from the mapset as well, otherwise they
        stay there and reappear in the map list of the mapset.
        """
        names = [stds.data["name"] for stds in self.selected_stds]

        if len(names) == 1:
            question = _("Do you really want to delete dataset <{m}>?").format(
                m=names[0]
            )
        elif len(names) <= 10:
            question = _("Do you really want to delete datasets <{m}>?").format(
                m=", ".join(names)
            )
        else:
            question = _("Do you really want to delete {n} datasets?").format(
                n=len(names)
            )

        if delete_maps:
            title = _("Delete dataset and maps")
            question += "\n\n" + (
                _("All maps registered in the dataset will be deleted as well.")
                if len(names) == 1
                else _("All maps registered in the datasets will be deleted as well.")
            )
        else:
            title = _("Delete dataset")

        if self._confirmDialog(question, title=title) != wx.ID_YES:
            return

        self.showNotification.emit(message=_("Deleting datasets..."))
        self.busy = wx.BusyCursor()

        deleted = []
        try:
            for stds_node, grassdb_node, location_node, mapset_node in zip(
                self.selected_stds,
                self.selected_grassdb,
                self.selected_location,
                self.selected_mapset,
                strict=True,
            ):
                gisrc, env = gs.create_environment(
                    grassdb_node.data["name"],
                    location_node.data["name"],
                    mapset_node.data["name"],
                )

                removed, cmd = self._runCommand(
                    "t.remove",
                    inputs=stds_node.data["name"],
                    type=stds_node.data["type"],
                    flags="df" if delete_maps else "f",
                    env=env,
                )
                gs.try_remove(gisrc)

                if removed == 0:
                    deleted.append(
                        (grassdb_node, location_node, mapset_node, stds_node)
                    )

            # Sent after all the removals, so that the mapset is read again
            # once for the whole selection and not once per dataset.
            for grassdb_node, location_node, mapset_node, stds_node in deleted:
                self._giface.grassdbChanged.emit(
                    grassdb=grassdb_node.data["name"],
                    location=location_node.data["name"],
                    mapset=mapset_node.data["name"],
                    element=stds_node.data["type"],
                    map=stds_node.data["name"],
                    action="delete",
                )
        finally:
            del self.busy

        self.UnselectAll()
        self.showNotification.emit(message=_("t.remove completed"))

    def OnExportStds(self, event):
        """Export a space time dataset"""
        stds_node = self.selected_stds[0]
        mapset_node = self.selected_mapset[0]
        stds_type = stds_node.data["type"]

        cmd = {"strds": "t.rast.export", "stvds": "t.vect.export"}.get(stds_type)
        if cmd:
            GUI(parent=self, giface=self._giface).ParseCommand(
                cmd=[
                    cmd,
                    f"input={stds_node.data['name']}@{mapset_node.data['name']}",
                ]
            )

    def OnDeleteMapset(self, event):
        """
        Delete selected mapset or mapsets
        """
        mapsets = []
        changes = []
        for i in range(len(self.selected_mapset)):
            # Append to the list of tuples
            mapsets.append(
                (
                    self.selected_grassdb[i].data["name"],
                    self.selected_location[i].data["name"],
                    self.selected_mapset[i].data["name"],
                )
            )
            changes.append(
                {
                    "grassdb": self.selected_grassdb[i].data["name"],
                    "location": self.selected_location[i].data["name"],
                    "mapset": self.selected_mapset[i].data["name"],
                    "action": "delete",
                    "element": "mapset",
                }
            )
        if delete_mapsets_interactively(self, mapsets):
            for change in changes:
                self._giface.grassdbChanged.emit(**change)

    def OnDeleteLocation(self, event):
        """
        Delete selected location or locations
        """
        locations = []
        changes = []
        for i in range(len(self.selected_location)):
            # Append to the list of tuples
            locations.append(
                (
                    self.selected_grassdb[i].data["name"],
                    self.selected_location[i].data["name"],
                )
            )
            changes.append(
                {
                    "grassdb": self.selected_grassdb[i].data["name"],
                    "location": self.selected_location[i].data["name"],
                    "action": "delete",
                    "element": "location",
                }
            )
        if delete_locations_interactively(self, locations):
            for change in changes:
                self._giface.grassdbChanged.emit(**change)

    def DownloadLocation(self, grassdb_node):
        """
        Download new location interactively.
        """
        grassdatabase, location, mapset = download_location_interactively(
            self, grassdb_node.data["name"]
        )
        if location:
            self._reloadGrassDBNode(grassdb_node)
            self.UpdateCurrentDbLocationMapsetNode()
            self.RefreshItems()

    def OnDownloadLocation(self, event):
        """
        Download location online
        """
        self.DownloadLocation(self.selected_grassdb[0])

    def DeleteGrassDb(self, grassdb_node):
        """
        Delete grassdb from disk.
        """
        grassdb = grassdb_node.data["name"]
        if delete_grassdb_interactively(self, grassdb):
            self.RemoveGrassDB(grassdb_node)

    def OnDeleteGrassDb(self, event):
        """
        Delete grassdb from disk.
        """
        self.DeleteGrassDb(self.selected_grassdb[0])

    def OnRemoveGrassDb(self, event):
        """
        Remove grassdb node from data catalogue.
        """
        self.RemoveGrassDB(self.selected_grassdb[0])

    def RemoveGrassDB(self, grassdb_node):
        """
        Remove grassdb node from tree
        and updates settings. Doesn't check if it's current db.
        """
        self.grassdatabases.remove(grassdb_node.data["name"])
        self._model.RemoveNode(grassdb_node)
        self.RefreshItems()

        # Update user's settings
        self._saveGrassDBs()

    def _selectedGrassDb(self):
        """
        Return the selected GRASS database node, None if there is not exactly one

        Nodes below the database in the tree populate the selected database as
        well, so the node type has to be checked explicitly. Only a database
        node itself can be removed.
        """
        if (
            self.mixed
            or self.selected_layer[0]
            or self.selected_stds[0]
            or self.selected_mapset[0]
            or self.selected_location[0]
            or len(self.selected_grassdb) != 1
        ):
            return None

        return self.selected_grassdb[0]

    def _getRemoveHandler(self):
        """
        Return the handler removing the selected items from the tree

        The returned handler is None if the selection cannot be removed. The
        conditions mirror the context menu items, so that the keyboard
        shortcuts never remove more than the menus offer.
        """
        if self.mixed:
            return None

        # Maps registered in a space-time dataset can only be unregistered
        if self.selected_stds_map[0]:
            return None

        if self.selected_layer[0]:
            _, _, currentMapset = self._isCurrent(gisenv())
            return self.OnDeleteMap if currentMapset else None

        if self.selected_stds[0]:
            # Removing a dataset only or also its maps is left to the
            # context menu, which offers both as separate items
            return None

        if self.selected_mapset[0]:
            return None if self._restricted else self.OnDeleteMapset

        if self.selected_location[0]:
            return None if self._restricted else self.OnDeleteLocation

        grassdb = self._selectedGrassDb()
        if grassdb:
            # The database in use cannot be removed from the catalog
            if grassdb.data["name"] == gisenv()["GISDBASE"]:
                return None
            return self.OnRemoveGrassDb

        return None

    def OnKeyUp(self, event):
        """
        Handle keyboard shortcuts for removing items from the data catalog

        Removal is handled on key up rather than key down, so that holding
        the key does not remove several items in a row. This matches the
        layer tree and the graphical modeler.
        """
        if event.GetKeyCode() != wx.WXK_DELETE:
            event.Skip()
            return

        # Keys belong to the label editor while a node is being renamed
        if self.GetEditControl():
            event.Skip()
            return

        # DefineItems leaves the selected item lists empty, which the removal
        # handlers index into
        selected = self.GetSelected()
        if not selected:
            event.Skip()
            return

        self.DefineItems(selected)

        if event.ControlDown() and event.ShiftDown():
            # Deleting a database from disk cannot be undone by adding it
            # back to the catalog, so it needs an extra modifier
            if self._selectedGrassDb() and not self._restricted:
                self.OnDeleteGrassDb(None)
                return
        else:
            handler = self._getRemoveHandler()
            if handler:
                handler(None)
                return

        event.Skip()

    def OnDisplayLayer(self, event):
        """
        Display layer in current graphics view
        """
        self.DisplayLayer()

    def DisplayLayer(self):
        """Display selected layer in current graphics view"""
        all_names = []
        names = {"raster": [], "vector": [], "raster_3d": []}
        for i in range(len(self.selected_layer)):
            if self.selected_layer[i] is None:
                continue
            item_data = self.selected_layer[i].data
            name = item_data.get(
                "map_id", f"{item_data['name']}@{self.selected_mapset[i].data['name']}"
            )

            names[item_data["type"]].append(name)
            all_names.append(name)
        # if self.selected_location[0].data['name'] == gisenv()['LOCATION_NAME'] and
        # self.selected_mapset[0]:
        for ltype, value in names.items():
            if value:
                self._giface.lmgr.AddMaps(list(reversed(value)), ltype, True)

        if len(self._giface.GetLayerList()) == 1:
            # zoom to map if there is only one map layer
            self._giface.GetMapWindow().ZoomToMap()

        Debug.msg(1, "Displayed layer(s): " + str(all_names))

    def OnBeginDrag(self, node, event):
        """Just copy necessary data"""
        self.DefineItems(self.GetSelected())
        if None not in self.selected_layer:
            event.Allow()
            self.OnCopyMap(event)
            Debug.msg(1, "DRAG")
        else:
            event.Veto()

    def OnEndDrag(self, node, event):
        """Copy layer into target"""
        self.copy_mode = wx.GetMouseState().ControlDown()
        if node:
            self.DefineItems([node])
            if None not in self.selected_mapset:
                event.Allow()
                Debug.msg(1, "DROP DONE")
                self.OnPasteMap(event)
            else:
                GMessage(
                    _(
                        "To move or copy maps to other project, "
                        "please drag them to a mapset in the "
                        "destination project"
                    ),
                    parent=self,
                )
                event.Veto()

    def SwitchMapset(self, grassdb, location, mapset, show_confirmation=False):
        """
        Switch to location and mapset interactively.
        Returns True if switching is successful.
        """
        if can_switch_mapset_interactive(self, grassdb, location, mapset):
            genv = gisenv()
            # Switch to mapset in the same location
            if grassdb == genv["GISDBASE"] and location == genv["LOCATION_NAME"]:
                switch_mapset_interactively(
                    self, self._giface, None, None, mapset, show_confirmation
                )
            # Switch to mapset in the same grassdb
            elif grassdb == genv["GISDBASE"]:
                switch_mapset_interactively(
                    self, self._giface, None, location, mapset, show_confirmation
                )
            # Switch to mapset in a different grassdb
            else:
                switch_mapset_interactively(
                    self, self._giface, grassdb, location, mapset, show_confirmation
                )
            return True
        return False

    def OnSwitchMapset(self, event):
        """Switch to location and mapset"""
        grassdb = self.selected_grassdb[0].data["name"]
        location = self.selected_location[0].data["name"]
        mapset = self.selected_mapset[0].data["name"]
        self.SwitchMapset(grassdb, location, mapset)

    def _updateAfterGrassdbChanged(
        self, action, element, grassdb, location, mapset=None, map=None, newname=None
    ):
        """Update tree after grassdata changed"""
        if element == "mapset":
            if action == "new":
                node = self.GetDbNode(grassdb=grassdb, location=location)
                if node:
                    self.InsertMapset(name=mapset, location_node=node)
            elif action == "delete":
                node = self.GetDbNode(grassdb=grassdb, location=location)
                if node:
                    self._reloadLocationNode(node)
                    self.UpdateCurrentDbLocationMapsetNode()
                    self.RefreshNode(node, recursive=True)
            elif action == "rename":
                node = self.GetDbNode(grassdb=grassdb, location=location, mapset=mapset)
                if node:
                    self._renameNode(node, newname)
        elif element == "location":
            if action == "new":
                node = self.GetDbNode(grassdb=grassdb)
                if not node:
                    node = self.InsertGrassDb(name=grassdb)
                if node:
                    self.InsertLocation(location, node)
            elif action == "delete":
                node = self.GetDbNode(grassdb=grassdb)
                if node:
                    self._reloadGrassDBNode(node)
                    self.UpdateCurrentDbLocationMapsetNode()
                    self.RefreshNode(node, recursive=True)
            elif action == "rename":
                node = self.GetDbNode(grassdb=grassdb, location=location)
                if node:
                    self._renameNode(node, newname)
        elif element == "grassdb":
            if action == "delete":
                node = self.GetDbNode(grassdb=grassdb)
                if node:
                    self.RemoveGrassDB(node)
        elif element in {"raster", "vector", "raster_3d"}:
            # when watchdog is used, it watches current mapset,
            # so we don't process any signals here,
            # instead the watchdog handler takes care of refreshing tree
            if (
                watchdog_used
                and self._watchingMapsetEnabled
                and grassdb == self.current_grassdb_node.data["name"]
                and location == self.current_location_node.data["name"]
                and mapset == self.current_mapset_node.data["name"]
            ):
                return
            if action == "new":
                node = self.GetDbNode(grassdb=grassdb, location=location, mapset=mapset)
                if node:
                    if map:
                        # reload entire mapset when using lazy loading
                        if not node.children and self._useLazyLoading():
                            self._reloadMapsetNode(node)
                            self.RefreshNode(node.parent, recursive=True)
                        # check if map already exists
                        elif not self._model.SearchNodes(
                            parent=node, name=map, type=element
                        ):
                            self.InsertLayer(
                                name=map, mapset_node=node, element_name=element
                            )
                    else:
                        # we know some maps created
                        self._reloadMapsetNode(node)
                        self.RefreshNode(node)
            elif action == "delete":
                node = self.GetDbNode(
                    grassdb=grassdb,
                    location=location,
                    mapset=mapset,
                    element_name=map,
                    element_type=element,
                )
                if node:
                    self._model.RemoveNode(node)
                    self.RefreshNode(node.parent, recursive=True)
            elif action == "rename":
                node = self.GetDbNode(
                    grassdb=grassdb,
                    location=location,
                    mapset=mapset,
                    element_name=map,
                    element_type=element,
                )
                if node:
                    self._renameNode(node, newname)

        elif element in STDS_TYPES:
            if action == "new":
                node = self.GetDbNode(grassdb=grassdb, location=location, mapset=mapset)
                if node:
                    self._reloadMapsetNode(node)
                    self.RefreshNode(node, recursive=True)

            elif action == "delete":
                node = self.GetDbNode(
                    grassdb=grassdb,
                    location=location,
                    mapset=mapset,
                    element_name=map,
                    element_type=element,
                )
                if node:
                    self._reloadMapsetNode(node.parent)
                    self.RefreshNode(node.parent, recursive=True)

            elif action == "rename":
                node = self.GetDbNode(
                    grassdb=grassdb,
                    location=location,
                    mapset=mapset,
                    element_name=map,
                    element_type=element,
                )
                if node:
                    self._renameNode(node, newname)

    def _updateAfterMapsetChanged(self):
        """Update tree after current mapset has changed"""
        db_node, location_node, mapset_node = self.GetCurrentDbLocationMapsetNode()
        # mapset is not in tree, create its node
        if not mapset_node:
            genv = gisenv()
            if not location_node:
                if not db_node:
                    self.InsertGrassDb(genv["GISDBASE"])
                else:
                    self.InsertLocation(genv["LOCATION_NAME"], db_node)
            else:
                self.InsertMapset(genv["MAPSET"], location_node)
        self.UpdateCurrentDbLocationMapsetNode()
        self._reloadMapsetNode(self.current_mapset_node)
        self.RefreshNode(self.current_mapset_node, recursive=True)
        self.ExpandCurrentMapset()
        self.RefreshItems()
        self._mapset_watchdog.ScheduleWatchCurrentMapset()

    def OnMetadata(self, event):
        """Show metadata of any raster/vector/3draster"""

        def done(event):
            gs.try_remove(event.userData)

        for i in range(len(self.selected_layer)):
            cmd: list[str] = []
            if self.selected_layer[i].data["type"] == "raster":
                cmd = ["r.info"]
            elif self.selected_layer[i].data["type"] == "vector":
                cmd = ["v.info"]
            elif self.selected_layer[i].data["type"] == "raster_3d":
                cmd = ["r3.info"]
            map_name = self.selected_layer[i].data.get(
                "map_id",
                f"{self.selected_layer[i].data['name']}@{self.selected_mapset[i].data['name']}",
            )

            cmd.append(f"map={map_name}")

            gisrc, env = gs.create_environment(
                self.selected_grassdb[i].data["name"],
                self.selected_location[i].data["name"],
                self.selected_mapset[i].data["name"],
            )
            # print output to command log area
            # temp gisrc file must be deleted onDone
            self._giface.RunCmd(cmd, env=env, onDone=done, userData=gisrc)

    def OnMetadataStds(self, event):
        """Show metadata natively using t.info"""

        def done(event):
            gs.try_remove(event.userData)

        stds_type = self.selected_stds[0].data["type"]
        stds_name = self.selected_stds[0].data["name"]
        mapset_name = self.selected_mapset[0].data["name"]

        cmd = ["t.info", f"type={stds_type}", f"input={stds_name}@{mapset_name}"]
        gisrc, env = gs.create_environment(
            self.selected_grassdb[0].data["name"],
            self.selected_location[0].data["name"],
            mapset_name,
        )
        self._giface.RunCmd(cmd, env=env, onDone=done, userData=gisrc)

    def OnShowProjection(self, event):
        """Show projection info of selected project (location)"""

        def done(event):
            gs.try_remove(event.userData)

        cmd = ["g.proj", "-p"]
        gisrc, env = gs.create_environment(
            self.selected_grassdb[0].data["name"],
            self.selected_location[0].data["name"],
            "PERMANENT",
        )
        self._giface.RunCmd(cmd, env=env, onDone=done, userData=gisrc)

    def OnShowRegion(self, event):
        """Show computational region of selected mapset"""

        def done(event):
            gs.try_remove(event.userData)

        cmd = ["g.region", "-p3"]
        gisrc, env = gs.create_environment(
            self.selected_grassdb[0].data["name"],
            self.selected_location[0].data["name"],
            self.selected_mapset[0].data["name"],
        )
        self._giface.RunCmd(cmd, env=env, onDone=done, userData=gisrc)

    def OnCopyName(self, event):
        """Copy layer name to clipboard"""
        if wx.TheClipboard.Open():
            do = wx.TextDataObject()
            text = []
            for i in range(len(self.selected_layer)):
                map_name = self.selected_layer[i].data.get(
                    "map_id",
                    f"{self.selected_layer[i].data['name']}@{self.selected_mapset[i].data['name']}",
                )
                text.append(map_name)
            do.SetText(",".join(text))
            wx.TheClipboard.SetData(do)
            wx.TheClipboard.Close()

    def Filter(self, text, element=None):
        """Filter tree based on name and type."""
        name = text.strip()
        if not name:
            self._model = self._orig_model
        else:
            try:
                compiled = re.compile(name)
            except re.error:
                return
            if element:
                self._model = self._orig_model.Filtered(
                    method="filtering", name=compiled, type=element
                )
            else:
                self._model = self._orig_model.Filtered(
                    method="filtering", name=compiled
                )

        self.UpdateCurrentDbLocationMapsetNode()
        self.RefreshItems()
        # A match can be a map registered in a space time dataset, which is
        # not reached by expanding the mapset alone. Expanding everything
        # below the mapset is only affordable while a filter is active.
        self.ExpandCurrentMapset(recursive=bool(name))
        if self._model.GetLeafCount(self._model.root) <= 50:
            self.ExpandAll()

    def OnReloadMapset(self, event):
        """Reload selected mapset"""
        node = self.selected_mapset[0]
        self._reloadMapsetNode(node)
        self.RefreshNode(node, recursive=True)
        self.ExpandNode(node, recursive=False)

    def OnCopyMapsetPath(self, event):
        """Copy path to mapset"""
        if wx.TheClipboard.Open():
            do = wx.TextDataObject()
            text = []
            for i in range(len(self.selected_mapset)):
                path = os.path.join(
                    self.selected_grassdb[i].data["name"],
                    self.selected_location[i].data["name"],
                    self.selected_mapset[i].data["name"],
                )
                text.append(path)
            do.SetText(",".join(text))
            wx.TheClipboard.SetData(do)
            wx.TheClipboard.Close()

    def OnCopyGrassDbPath(self, event):
        """Copy path to GRASS database"""
        if wx.TheClipboard.Open():
            do = wx.TextDataObject()
            paths = [db.data["name"] for db in self.selected_grassdb]
            do.SetText("\n".join(paths))
            wx.TheClipboard.SetData(do)
            wx.TheClipboard.Close()

    def OnReloadLocation(self, event):
        """Reload all mapsets in selected location"""
        node = self.selected_location[0]
        self._reloadLocationNode(node)
        self.UpdateCurrentDbLocationMapsetNode()
        self.RefreshNode(node, recursive=True)
        self.ExpandNode(node, recursive=False)

    def OnCopyLocationPath(self, event):
        """Copy path to project (location)"""
        if wx.TheClipboard.Open():
            do = wx.TextDataObject()
            text = []
            for i in range(len(self.selected_location)):
                path = os.path.join(
                    self.selected_grassdb[i].data["name"],
                    self.selected_location[i].data["name"],
                )
                text.append(path)
            do.SetText("\n".join(text))
            wx.TheClipboard.SetData(do)
            wx.TheClipboard.Close()

    def OnRegisterStds(self, event):
        """Launch t.register dialog pre-filled with selected dataset"""
        stds_node = self.selected_stds[0]
        mapset_node = self.selected_mapset[0]
        map_type = STDS_TO_MAP_TYPE[stds_node.data["type"]]

        GUI(parent=self, giface=self._giface).ParseCommand(
            cmd=[
                "t.register",
                f"input={stds_node.data['name']}@{mapset_node.data['name']}",
                f"type={map_type}",
            ]
        )

    def OnUnregisterStds(self, event):
        """Launch t.unregister dialog pre-filled with selected dataset"""
        stds_node = self.selected_stds[0]
        mapset_node = self.selected_mapset[0]
        map_type = STDS_TO_MAP_TYPE[stds_node.data["type"]]

        GUI(parent=self, giface=self._giface).ParseCommand(
            cmd=[
                "t.unregister",
                f"input={stds_node.data['name']}@{mapset_node.data['name']}",
                f"type={map_type}",
            ]
        )

    def OnUnregisterStdsMap(self, event):
        """Unregister selected maps from their temporal datasets natively"""
        stds_groups = {}
        for map_node in self.selected_stds_map:
            stds_node = map_node.parent
            if stds_node not in stds_groups:
                stds_groups[stds_node] = []
            stds_groups[stds_node].append(map_node)

        num_maps = len(self.selected_stds_map)
        if num_maps == 1:
            question = _("Do you really want to unregister map <{m}>?").format(
                m=self.selected_stds_map[0].data["name"]
            )
        else:
            question = _("Do you really want to unregister {n} maps?").format(
                n=num_maps
            )

        if self._confirmDialog(question, title=_("Unregister map")) != wx.ID_YES:
            return

        if num_maps == 1:
            msg = _("Unregistering map...")
        else:
            msg = _("Unregistering {c} maps...").format(c=num_maps)
        self.showNotification.emit(message=msg)

        success_count = 0
        mapsets_to_refresh = set()

        for stds_node, map_nodes in stds_groups.items():
            mapset_node = stds_node.parent
            location_node = mapset_node.parent
            grassdb_node = location_node.parent

            mapset_name = mapset_node.data["name"]
            stds_name = stds_node.data["name"]
            map_type = map_nodes[0].data["type"]

            # A vector shown as one node can be registered with several
            # layers, and each of those ids has to be unregistered.
            maps = ",".join(
                registered_id
                for node in map_nodes
                for registered_id in node.data["registered_ids"]
            )

            gisrc, env = gs.create_environment(
                grassdb_node.data["name"],
                location_node.data["name"],
                mapset_name,
            )

            unregistered, cmd = self._runCommand(
                "t.unregister",
                input=stds_name,
                type=map_type,
                maps=maps,
                env=env,
            )

            gs.try_remove(gisrc)

            if unregistered == 0:
                success_count += len(map_nodes)
                # The unregistered maps are known here, so the tree is
                # updated in place instead of reloading the mapset again.
                for map_node in map_nodes:
                    self._model.RemoveNode(map_node)
                self._unhideMapsInMapset(
                    mapset_node, [n.data["map_id"] for n in map_nodes], map_type
                )
                mapsets_to_refresh.add(mapset_node)

        if success_count > 0:
            for m_node in mapsets_to_refresh:
                self.RefreshNode(m_node, recursive=True)

            if success_count == 1:
                msg = _("Successfully unregistered map")
            else:
                msg = _("Successfully unregistered {c} maps").format(c=success_count)
            self.showNotification.emit(message=msg)
            self.UnselectAll()

    def OnDisplayTemporalExtent(self, event):
        """Launch g.gui.timeline for one or more selected datasets"""
        inputs = [
            f"{n.data['name']}@{m.data['name']}"
            for n, m in zip(self.selected_stds, self.selected_mapset, strict=True)
        ]
        self._giface.RunCmd(["g.gui.timeline", f"inputs={','.join(inputs)}"])

    def OnDisplayAnimation(self, event):
        """Animate the selected dataset in the Animation Tool"""
        stds_node = self.selected_stds[0]
        mapset_node = self.selected_mapset[0]

        map_count = len(stds_node.children)
        if map_count > 500:
            question = _(
                "Dataset <{n}> has {c} maps. All of them are rendered before "
                "the animation starts, which can take a long time and a lot "
                "of memory.\n\nDo you really want to animate it?"
            ).format(n=stds_node.data["name"], c=map_count)
            if self._confirmDialog(question, title=_("Display animation")) != wx.ID_YES:
                return

        if isinstance(self._giface, StandaloneGrassInterface):
            # There is no main window to add a page to, so the tool gets its
            # own window, the same way as when started by g.gui.animation.
            from animation.frame import AnimationFrame

            animation = AnimationFrame(parent=self, giface=self._giface)
            animation.CentreOnScreen()
            animation.Show()
        else:
            animation = self._giface.lmgr.OpenAnimationTool()

        animation.AnimateStds(
            f"{stds_node.data['name']}@{mapset_node.data['name']}",
            stds_node.data["type"],
        )

    def OnUpdateMetadata(self, event):
        """Launch t.support dialog to update dataset metadata"""
        stds_node = self.selected_stds[0]
        mapset_node = self.selected_mapset[0]
        stds_type = stds_node.data["type"]

        GUI(parent=self, giface=self._giface).ParseCommand(
            cmd=[
                "t.support",
                f"input={stds_node.data['name']}@{mapset_node.data['name']}",
                f"type={stds_type}",
            ]
        )

    def OnMergeStds(self, event):
        """Launch t.merge dialog pre-filled with selected datasets"""
        stds_types = {node.data["type"] for node in self.selected_stds}
        if len(stds_types) > 1:
            GMessage(
                _("Cannot merge temporal datasets of different types."), parent=self
            )
            return

        stds_type = list(stds_types)[0]
        inputs = [
            f"{n.data['name']}@{m.data['name']}"
            for n, m in zip(self.selected_stds, self.selected_mapset, strict=True)
        ]

        GUI(parent=self, giface=self._giface).ParseCommand(
            cmd=["t.merge", f"inputs={','.join(inputs)}", f"type={stds_type}"]
        )

    def OnReloadGrassdb(self, event):
        """Reload all mapsets in selected grass db"""
        node = self.selected_grassdb[0]
        self.busy = wx.BusyCursor()
        self.thread.Run(
            callable=self._reloadGrassDBNode,
            grassdb_node=node,
            ondone=self._onDoneReloadingGrassdb,
            userdata={"node": node},
        )

    def _onDoneReloadingGrassdb(self, event):
        del self.busy
        self.UpdateCurrentDbLocationMapsetNode()
        self.RefreshNode(event.userdata["node"], recursive=True)
        self.ExpandNode(event.userdata["node"], recursive=False)

    def _getNewMapName(self, message, title, value, element, mapset, env, pending=()):
        """Dialog for simple text entry"""
        dlg = NameEntryDialog(
            parent=self,
            message=message,
            caption=title,
            element=element,
            env=env,
            mapset=mapset,
            pending=pending,
        )
        dlg.SetValue(value)
        name = dlg.GetValue() if dlg.ShowModal() == wx.ID_OK else None
        dlg.Destroy()

        return name

    def _confirmDialog(self, question, title):
        """Confirm dialog"""
        dlg = wx.MessageDialog(self, question, title, wx.YES_NO | wx.NO_DEFAULT)
        res = dlg.ShowModal()
        dlg.Destroy()
        return res

    def _getMapsetsInSearchPath(self):
        """Names of the mapsets in the current search path

        Tools reading a dataset (t.merge, g.gui.timeline) only see datasets
        of these mapsets. Returns an empty set when the search path cannot
        be read, which disables those tools rather than letting them fail.
        """
        try:
            return set(
                self.tools.g_mapsets(format="json", flags="p", quiet=True)["mapsets"]
            )
        except ToolError:
            return set()

    def _selectedStdsAreAccessible(self):
        """Whether the current session can read all the selected datasets

        Tools started without an environment (t.merge, g.gui.timeline,
        t.rast.export) run in the current project and see only the mapsets
        of its search path. The mapset name alone does not decide this,
        because mapset names can repeat across projects.
        """
        genv = gisenv()
        accessible = self._getMapsetsInSearchPath()
        return all(
            grassdb.data["name"] == genv["GISDBASE"]
            and location.data["name"] == genv["LOCATION_NAME"]
            and mapset.data["name"] in accessible
            for grassdb, location, mapset in zip(
                self.selected_grassdb,
                self.selected_location,
                self.selected_mapset,
                strict=True,
            )
        )

    def _popupMenuStds(self):
        """Create dedicated popup menu for space time datasets"""
        menu = Menu()

        is_active = self.selected_mapset[0] == self.current_mapset_node
        is_accessible = self._selectedStdsAreAccessible()
        stds_type = self.selected_stds[0].data["type"]

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Register maps"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnRegisterStds, item)
        item.Enable(is_active)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Unregister maps"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnUnregisterStds, item)
        item.Enable(is_active)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Update metadata"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnUpdateMetadata, item)
        item.Enable(is_active)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Display &temporal extent"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDisplayTemporalExtent, item)
        item.Enable(HAS_MATPLOTLIB and is_accessible)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Display &animation"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDisplayAnimation, item)
        item.Enable(
            is_accessible
            and stds_type in {"strds", "stvds"}
            and bool(self.selected_stds[0].children)
        )

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Rename dataset"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnRenameStds, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Delete dataset only"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDeleteStds, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Delete dataset and maps"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDeleteStdsAndMaps, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Export dataset"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnExportStds, item)
        item.Enable(is_accessible and stds_type in {"strds", "stvds"})

        menu.AppendSeparator()

        item = wx.MenuItem(menu, wx.ID_ANY, _("Show &metadata"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnMetadataStds, item)

        self.PopupMenu(menu)
        menu.Destroy()

    def _popupMenuStdsMap(self):
        """Create popup menu for maps inside a temporal dataset"""
        menu = Menu()
        genv = gisenv()

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Copy"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCopyMap, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Copy &name"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCopyName, item)

        if not isinstance(self._giface, StandaloneGrassInterface):
            if all(
                each.data["name"] == genv["LOCATION_NAME"]
                for each in self.selected_location
            ):
                if len(self.selected_layer) > 1:
                    item = wx.MenuItem(menu, wx.ID_ANY, _("&Display layers"))
                else:
                    item = wx.MenuItem(menu, wx.ID_ANY, _("&Display layer"))
                menu.AppendItem(item)
                self.Bind(wx.EVT_MENU, self.OnDisplayLayer, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Show &metadata"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnMetadata, item)

        menu.AppendSeparator()

        if len(self.selected_layer) > 1:
            item = wx.MenuItem(menu, wx.ID_ANY, _("&Unregister maps"))
        else:
            item = wx.MenuItem(menu, wx.ID_ANY, _("&Unregister map"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnUnregisterStdsMap, item)

        self.PopupMenu(menu)
        menu.Destroy()

    def _popupMenuLayer(self):
        """Create popup menu for layers"""
        menu = Menu()
        genv = gisenv()

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Cut"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnMoveMap, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Copy"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCopyMap, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Copy &name"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCopyName, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Paste"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnPasteMap, item)
        if not self.copy_layer:
            item.Enable(False)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Delete"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDeleteMap, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Rename"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnRenameMap, item)
        item.Enable(len(self.selected_layer) == 1)

        menu.AppendSeparator()

        if not isinstance(self._giface, StandaloneGrassInterface):
            if all(
                each.data["name"] == genv["LOCATION_NAME"]
                for each in self.selected_location
            ):
                if len(self.selected_layer) > 1:
                    item = wx.MenuItem(menu, wx.ID_ANY, _("&Display layers"))
                else:
                    item = wx.MenuItem(menu, wx.ID_ANY, _("&Display layer"))
                menu.AppendItem(item)
                self.Bind(wx.EVT_MENU, self.OnDisplayLayer, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Show &metadata"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnMetadata, item)

        self.PopupMenu(menu)
        menu.Destroy()

    def _popupMenuMapset(self):
        """Create popup menu for mapsets"""
        menu = Menu()
        genv = gisenv()

        item = wx.MenuItem(menu, wx.ID_ANY, _("Create &temporal dataset"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCreateStds, item)
        if self.selected_mapset[0] != self.current_mapset_node:
            item.Enable(False)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Paste"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnPasteMap, item)
        if not self.copy_layer:
            item.Enable(False)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Switch mapset"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnSwitchMapset, item)
        if (
            self.selected_grassdb[0].data["name"] == genv["GISDBASE"]
            and self.selected_location[0].data["name"] == genv["LOCATION_NAME"]
            and self.selected_mapset[0].data["name"] == genv["MAPSET"]
        ):
            item.Enable(False)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Delete mapset"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDeleteMapset, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Rename mapset"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnRenameMapset, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Re&load mapset"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnReloadMapset, item)

        menu.AppendSeparator()
        item = wx.MenuItem(menu, wx.ID_ANY, _("Show computational region"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnShowRegion, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Copy path"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCopyMapsetPath, item)

        self.PopupMenu(menu)
        menu.Destroy()

    def _popupMenuLocation(self):
        """Create popup menu for locations"""
        menu = Menu()

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Create mapset"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCreateMapset, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Delete project"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDeleteLocation, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Rename project"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnRenameLocation, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Re&load project"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnReloadLocation, item)

        menu.AppendSeparator()
        item = wx.MenuItem(menu, wx.ID_ANY, _("Show projection info"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnShowProjection, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Copy path"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCopyLocationPath, item)

        self.PopupMenu(menu)
        menu.Destroy()

    def _popupMenuGrassDb(self):
        """Create popup menu for grass db"""
        menu = Menu()
        genv = gisenv()

        node = self.selected_grassdb[0]
        db_path = node.data["name"]

        grassdbs = UserSettings.Get(group="datacatalog", key="grassdbs") or {}
        items = grassdbs.get("items", [])
        has_label = any(item["path"] == db_path and item["label"] for item in items)
        label_text = _("Change Label") if has_label else _("Set Label")

        # Set Label / Change Label
        item = wx.MenuItem(menu, wx.ID_ANY, label_text)
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, lambda e: self.EditLabel(self.GetSelections()[0]), item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Copy path"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCopyGrassDbPath, item)

        # Remove Label (only if its exists)
        if has_label:
            item = wx.MenuItem(menu, wx.ID_ANY, _("Remove Label"))
            menu.AppendItem(item)
            self.Bind(wx.EVT_MENU, lambda e: self.OnRemoveLabel(db_path), item)

        menu.AppendSeparator()

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Create new project (location)"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCreateLocation, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Download sample project (location)"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDownloadLocation, item)

        item = wx.MenuItem(
            menu, wx.ID_ANY, _("&Remove GRASS database from data catalog")
        )
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnRemoveGrassDb, item)
        if self.selected_grassdb[0].data["name"] == genv["GISDBASE"]:
            item.Enable(False)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Delete GRASS database from disk"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDeleteGrassDb, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Re&load database"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnReloadGrassdb, item)

        self.PopupMenu(menu)
        menu.Destroy()

    def _popupMenuElement(self):
        """Create popup menu for elements"""
        menu = Menu()
        item = wx.MenuItem(menu, wx.ID_ANY, _("&Paste"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnPasteMap, item)
        if not self.copy_layer:
            item.Enable(False)

        self.PopupMenu(menu)
        menu.Destroy()

    def _popupMenuMultipleLocations(self):
        """Create popup menu for multiple selected locations"""
        menu = Menu()
        item = wx.MenuItem(menu, wx.ID_ANY, _("&Delete projects (locations)"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDeleteLocation, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Copy paths"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCopyLocationPath, item)

        self.PopupMenu(menu)
        menu.Destroy()

    def _popupMenuMultipleGrassDbs(self):
        """Create popup menu for multiple selected grass databases"""
        menu = Menu()
        item = wx.MenuItem(menu, wx.ID_ANY, _("Copy paths"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCopyGrassDbPath, item)
        self.PopupMenu(menu)
        menu.Destroy()

    def _popupMenuMultipleMapsets(self):
        """Create popup menu for multiple selected mapsets"""
        menu = Menu()
        item = wx.MenuItem(menu, wx.ID_ANY, _("&Delete mapsets"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDeleteMapset, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Copy paths"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnCopyMapsetPath, item)

        self.PopupMenu(menu)
        menu.Destroy()

    def _popupMenuMultipleStds(self):
        """Create popup menu for multiple selected space time datasets"""
        menu = Menu()

        is_accessible = self._selectedStdsAreAccessible()

        item = wx.MenuItem(menu, wx.ID_ANY, _("Display &temporal extent"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDisplayTemporalExtent, item)
        item.Enable(HAS_MATPLOTLIB and is_accessible)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Merge datasets"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnMergeStds, item)
        item.Enable(is_accessible)

        item = wx.MenuItem(menu, wx.ID_ANY, _("&Delete datasets only"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDeleteStds, item)

        item = wx.MenuItem(menu, wx.ID_ANY, _("Delete datasets and maps"))
        menu.AppendItem(item)
        self.Bind(wx.EVT_MENU, self.OnDeleteStdsAndMaps, item)

        self.PopupMenu(menu)
        menu.Destroy()

    def OnRemoveLabel(self, path):
        """Remove label for database."""
        grassdbs = UserSettings.Get(group="datacatalog", key="grassdbs") or {}
        items = grassdbs.get("items", [])

        for item in items:
            if item["path"] == path:
                label_name = item.get("label", path)

                dlg = wx.MessageDialog(
                    self,
                    message=_("Remove label '{label}' for this database?").format(
                        label=label_name
                    ),
                    caption=_("Remove Label"),
                    style=wx.YES_NO | wx.ICON_QUESTION,
                )

                if dlg.ShowModal() == wx.ID_YES:
                    item["label"] = None
                    grassdbs["items"] = items
                    UserSettings.Set(
                        group="datacatalog", key="grassdbs", value=grassdbs
                    )
                    UserSettings.SaveToFile()
                    self.RefreshNode(self.selected_grassdb[0], recursive=False)

                dlg.Destroy()
                break

    def _popupMenuEmpty(self):
        """Create empty popup when multiple different types of items are selected"""
        menu = Menu()
        item = wx.MenuItem(menu, wx.ID_ANY, _("No available options"))
        menu.AppendItem(item)
        item.Enable(False)
        self.PopupMenu(menu)
        menu.Destroy()
