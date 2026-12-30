import os

from sysfs import read_str
from tdp.firmware_attr import FirmwareAttrBackend


class MsiClawA8FirmwareBackend(FirmwareAttrBackend):
    """MSI Claw A8 firmware ABI, gated to its exact board identifier."""

    def __init__(
        self,
        fallback,
        root="/",
        safety_lock_path=None,
        write_max_ac=None,
    ):
        super().__init__(
            "msi-wmi-platform",
            fallback,
            root=root,
            is_generic=True,
            write_max_ac=write_max_ac,
            safety_lock_path=safety_lock_path,
            reselection_safe_after_use=True,
        )
        self.name = "msi-claw-a8-firmware"
        self.supported = (
            read_str(os.path.join(root, "sys/class/dmi/id/board_name")) == "MS-1T8K"
            and self._dir is not None
            and len(self._primary_rails) == 3
        )
        self.supports_levels = self.supported

    # Until something sets its limits they read zero, which the firmware refuses to take back.
    def _rollback_transaction(self, surfaces, snapshot, *args, **options):
        if not all(snapshot.values()):
            snapshot = dict.fromkeys(snapshot, self.get_limits().default_w)
        return super()._rollback_transaction(surfaces, snapshot, *args, **options)

    def _restore_transaction(self):
        saved = (self._runtime_lock_payload or {}).get("snapshot")
        if not isinstance(saved, dict) or all(saved.values()):
            return super()._restore_transaction()
        return self._drop_transaction("its limits were not set")

    def factory_power(self):
        return (self.get_limits().default_w,) * 3 if self.supported else None

    def get_limits(self):
        return self._fallback

    def _profile_rail_max(self, attr):
        if attr == "ppt_pl2_sppt":
            return 37
        if attr == "ppt_pl3_fppt":
            return 55
        return self._fallback.max_ac_w
