using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.SceneManagement;

namespace Larry.Migration
{
    // Unity 6 cannot read these two Unity 4 NavMesh blobs. Rebuild each
    // room from its own collision geometry before Larry is spawned.
    public sealed class BarNavigation : MonoBehaviour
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
            HashSet<string> obstacles;
            switch (scene.path)
            {
                case "Assets/Scenes/Room100BarExterior.unity":
                    // ParticleCollision is above the sidewalk and only receives effects.
                    obstacles = new HashSet<string> { "TelephonePoleCollision" };
                    break;
                case "Assets/Scenes/Room110BarInterior.unity":
                    obstacles = new HashSet<string> {
                        "Block_Bar", "Block_SideStool", "Block_WallRight", "Block_WallLeft", "Block_Console"
                    };
                    break;
                default:
                    return;
            }

            BoxCollider floor = null;
            var sources = new List<NavMeshBuildSource>();
            foreach (var root in scene.GetRootGameObjects())
            {
                foreach (var box in root.GetComponentsInChildren<BoxCollider>())
                {
                    if (box.transform.parent?.name != "NavigationStatics")
                        continue;
                    if (box.name == "WalkArea" && box.CompareTag("PlayerWalkArea"))
                        floor = box;
                    else if (obstacles.Remove(box.name))
                        sources.Add(Box(box, 1));
                }
            }
            if (!floor || obstacles.Count != 0)
                throw new InvalidOperationException($"Missing navigation geometry in {scene.name}.");
            sources.Add(Box(floor, 0));
            var settings = NavMesh.GetSettingsByID(0);
            settings.agentRadius = 0.5f;
            settings.agentHeight = 2f;
            settings.agentSlope = 45f;
            settings.agentClimb = 0.4f;
            var bounds = floor.bounds;
            bounds.Expand(4f);
            var owner = floor.gameObject.AddComponent<BarNavigation>();
            owner.data = NavMeshBuilder.BuildNavMeshData(settings, sources, bounds, Vector3.zero, Quaternion.identity);
            if (!owner.data)
                throw new InvalidOperationException($"Could not build the NavMesh in {scene.name}.");
            owner.instance = NavMesh.AddNavMeshData(owner.data);
            if (!owner.instance.valid || !NavMesh.SamplePosition(floor.bounds.center, out _, 1f, NavMesh.AllAreas))
                throw new InvalidOperationException($"No reachable NavMesh in {scene.name}.");
        }

        private static NavMeshBuildSource Box(BoxCollider box, int area)
        {
            var t = box.transform;
            return new NavMeshBuildSource
            {
                shape = NavMeshBuildSourceShape.Box,
                transform = Matrix4x4.TRS(t.TransformPoint(box.center), t.rotation, Vector3.one),
                size = Vector3.Scale(box.size, t.lossyScale),
                area = area
            };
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
