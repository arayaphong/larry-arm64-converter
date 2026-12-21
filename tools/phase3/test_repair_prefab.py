import unittest

from repair_prefab import KEEP_OWNER, NEW_ID, OLD_ID, REMAP_OWNER, repair_yaml


def owner(local_id, component):
    return (f"--- !u!1 &{local_id}\nGameObject:\n  m_Component:\n"
            f"  - 114: {{fileID: {component}}}\n")


def component(local_id, game_object, script=0):
    return (f"--- !u!114 &{local_id}\nMonoBehaviour:\n"
            f"  m_GameObject: {{fileID: {game_object}}}\n  m_Script: {{fileID: {script}}}\n")


class RepairPrefabTests(unittest.TestCase):
    def setUp(self):
        self.prefab = (owner(KEEP_OWNER, OLD_ID) + owner(REMAP_OWNER, OLD_ID)
                       + component(OLD_ID, REMAP_OWNER) + component(OLD_ID, KEEP_OWNER))

    def test_remaps_only_the_selected_component_with_its_owner(self):
        self.assertEqual(repair_yaml(self.prefab),
                         owner(KEEP_OWNER, OLD_ID) + owner(REMAP_OWNER, NEW_ID)
                         + component(NEW_ID, REMAP_OWNER) + component(OLD_ID, KEEP_OWNER))

    def test_refuses_unreviewed_references_and_replacement_id_collision(self):
        with self.assertRaisesRegex(ValueError, "exactly two references"):
            repair_yaml(self.prefab + owner(17, OLD_ID))
        with self.assertRaisesRegex(ValueError, "unexpected duplicate component IDs"):
            repair_yaml(self.prefab + component(NEW_ID, 17))
        with self.assertRaisesRegex(ValueError, "owner or script reference"):
            repair_yaml(self.prefab.replace(component(OLD_ID, REMAP_OWNER), component(OLD_ID, REMAP_OWNER, 17)))
