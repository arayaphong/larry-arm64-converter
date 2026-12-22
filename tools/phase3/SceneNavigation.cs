using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.SceneManagement;

namespace Larry.Migration
{
    // Unity 6 can't use the Unity 4 navigation blobs. Load the authored collision
    // geometry before Start, when the actors in the new scene begin to spawn.
    public sealed class SceneNavigation : MonoBehaviour
    {
        private NavMeshData data;
        private NavMeshDataInstance instance;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        private static void Register()
        {
            SceneManager.sceneLoaded -= Load;
            SceneManager.sceneLoaded += Load;
        }

        private static void Load(Scene scene, LoadSceneMode mode)
        {
            var geometry = FindGeometry(scene);
            if (!geometry || geometry.TryGetComponent<SceneNavigation>(out _))
                return;

            // Individual floors (e.g. the street and fire escape) can be
            // deactivated independently. The parent lives for the whole scene.
            var owner = geometry.gameObject.AddComponent<SceneNavigation>();
            owner.data = Build(geometry);
            owner.instance = NavMesh.AddNavMeshData(owner.data);
            if (!owner.instance.valid)
                throw new InvalidOperationException($"Could not register navigation in {scene.name}.");
            AlignWalkIns(scene);
        }

        // Some entry markers also serve as exit destinations. Project these
        // markers once, before LarrySpawnPoint creates an enabled agent. The
        // street entrance in Room160 is about 3.43 units below the slope.
        public static void AlignWalkIns(Scene scene)
        {
            foreach (var root in scene.GetRootGameObjects())
            {
                foreach (var entry in root.GetComponentsInChildren<LarrySpawnPoint>(true))
                {
                    var start = entry.m_WalkFromObject;
                    if (start && NavMesh.SamplePosition(start.transform.position, out var hit, 4f, NavMesh.AllAreas))
                        start.transform.position = hit.position;
                }
            }
        }

        public static Transform FindGeometry(Scene scene)
        {
            if (!scene.path.StartsWith("Assets/Scenes/Room", StringComparison.Ordinal))
                return null;
            foreach (var root in scene.GetRootGameObjects())
            {
                foreach (var node in root.GetComponentsInChildren<Transform>())
                {
                    // Room120 uses a different spelling. Some close-ups have
                    // an empty group, and transition triggers share the tag.
                    if (node.name != "NavigationStatics" && node.name != "NavigationStatistics")
                        continue;
                    foreach (Transform child in node)
                        if (child.gameObject.activeInHierarchy && child.CompareTag("PlayerWalkArea"))
                            return node;
                }
            }
            return null;
        }

        public static NavMeshData Build(Transform geometry)
        {
            var sources = new List<NavMeshBuildSource>();
            var bounds = new Bounds();
            int floors = 0;
            foreach (var collider in geometry.GetComponentsInChildren<Collider>())
            {
                if (collider.transform.parent != geometry)
                    continue;
                bool floor = collider.CompareTag("PlayerWalkArea");
                if (floor)
                {
                    if (floors++ == 0)
                        bounds = collider.bounds;
                    else
                        bounds.Encapsulate(collider.bounds);
                }
                // Disabled colliders still describe scenery baked into the old
                // mesh. Ignore inactive objects, input masks and particle effects.
                else if (!IsObstacle(collider.name))
                    continue;
                sources.Add(Source(collider, floor ? 0 : 1));
            }
            if (floors == 0)
                throw new InvalidOperationException($"Missing walk area in {geometry.gameObject.scene.name}.");

            var settings = NavMesh.GetSettingsByID(0);
            settings.agentRadius = 0.5f;
            settings.agentHeight = 2f;
            settings.agentSlope = 45f;
            settings.agentClimb = 0.4f;
            settings.minRegionArea = 2f;
            // Resolve the narrow seams between adjacent sloping floor boxes.
            settings.overrideVoxelSize = true;
            settings.voxelSize = 0.08f;
            bounds.Expand(4f);
            var result = NavMeshBuilder.BuildNavMeshData(settings, sources, bounds, Vector3.zero, Quaternion.identity);
            if (!result)
                throw new InvalidOperationException($"Could not build navigation in {geometry.gameObject.scene.name}.");
            return result;
        }

        private static bool IsObstacle(string name) =>
            name == "TelephonePoleCollision" || name == "TrashBlock" ||
            (name.StartsWith("Block_", StringComparison.Ordinal) && !name.EndsWith("_InputOnly", StringComparison.Ordinal));

        private static NavMeshBuildSource Source(Collider collider, int area)
        {
            var t = collider.transform;
            if (collider is BoxCollider box)
            {
                var size = Vector3.Scale(box.size, t.lossyScale);
                return new NavMeshBuildSource
                {
                    shape = NavMeshBuildSourceShape.Box,
                    transform = Matrix4x4.TRS(t.TransformPoint(box.center), t.rotation, Vector3.one),
                    size = new Vector3(Mathf.Abs(size.x), Mathf.Abs(size.y), Mathf.Abs(size.z)),
                    area = area
                };
            }
            if (collider is MeshCollider mesh && mesh.sharedMesh && mesh.sharedMesh.isReadable)
                return new NavMeshBuildSource
                {
                    shape = NavMeshBuildSourceShape.Mesh,
                    sourceObject = mesh.sharedMesh,
                    transform = t.localToWorldMatrix,
                    area = area
                };
            throw new InvalidOperationException($"Unsupported navigation collider {t.name} in {t.gameObject.scene.name}.");
        }

        private void OnDestroy()
        {
            if (instance.valid)
                instance.Remove();
            if (data)
                Destroy(data);
        }
    }
}
