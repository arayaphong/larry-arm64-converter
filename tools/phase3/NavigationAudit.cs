using System;
using System.IO;
using System.Linq;
using Larry.Migration;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.SceneManagement;

namespace Larry.Editor
{
    // Run in a disposable batch project after AssetProbe.RunSceneAudit.
    public static class NavigationAudit
    {
        public static void Run()
        {
            var args = Environment.GetCommandLineArgs();
            int flag = Array.IndexOf(args, "-larryNavigationReport");
            if (flag < 0 || flag + 1 == args.Length || !Application.isBatchMode)
                throw new InvalidOperationException("Expected batch mode and -larryNavigationReport <path>.");
            var scenes = EditorBuildSettings.scenes.Where(b => b.enabled).ToArray();
            if (scenes.Length != 51 || scenes.Select(b => b.path).Distinct().Count() != 51)
                throw new InvalidDataException("Run the scene audit first to restore the 51 build scenes.");

            int rooms = 0, spawns = 0, entries = 0, taxis = 0, guards = 0, doors = 0;
            using var file = new StreamWriter(args[flag + 1]);
            file.WriteLine("scene\ttriangles\tspawns\twalkIns\ttaxis");
            foreach (var build in scenes)
            {
                var scene = EditorSceneManager.OpenScene(build.path, OpenSceneMode.Single);
                var roots = scene.GetRootGameObjects();
                T[] Find<T>() where T : Component =>
                    roots.SelectMany(root => root.GetComponentsInChildren<T>(true)).ToArray();
                var points = Find<LarrySpawnPoint>();
                var cabs = Find<TaxiInExterior>();
                var geometry = SceneNavigation.FindGeometry(scene);
                if (!geometry)
                {
                    if (points.Length != 0 || cabs.Length != 0 || Find<NPCThug>().Length != 0)
                        throw new InvalidDataException($"No navigation for actors in {scene.name}.");
                    continue;
                }

                var data = SceneNavigation.Build(geometry);
                var instance = NavMesh.AddNavMeshData(data);
                try
                {
                    if (!instance.valid || points.Length == 0)
                        throw new InvalidDataException($"Invalid navigation or missing spawns in {scene.name}.");
                    int triangles = NavMesh.CalculateTriangulation().indices.Length / 3;
                    SceneNavigation.AlignWalkIns(scene);
                    var anchor = (points.FirstOrDefault(p => p.name == "Default") ?? points[0]).gameObject;
                    int walks = 0;
                    foreach (var p in points)
                    {
                        if (p.m_WalkFromObject)
                        {
                            PathBetween(p.m_WalkFromObject, p.gameObject, 0.05f);
                            walks++;
                        }

                        // These entrances are on another level. The game's
                        // fall/landing scripts, not walk paths, connect them.
                        if (scene.name == "Room160BarAlley" && p.name == "FromBarExterior")
                            PathBetween(p.gameObject, Find<BarAlleyFall>().Single().m_LarryStreetPosition);
                        else if (scene.name == "Room380Rooftop" && p.name == "FromEveCloseUp")
                            PathBetween(p.gameObject, Find<RooftopOlga>().Single().m_LandSpawn);
                        else
                            PathBetween(anchor, p.gameObject);
                    }
                    foreach (var cab in cabs)
                    {
                        PathBetween(cab.m_SpawnFromTaxi, cab.m_DestinationFromTaxi);
                        if (scene.name == "Room300CasinoExterior")
                        {
                            var door = Find<Transform>().Single(t => t.name == "CasinoExtranceDestinationObject");
                            PathBetween(cab.m_DestinationFromTaxi, door.gameObject);
                            doors++;
                        }
                    }
                    foreach (var thug in Find<NPCThug>())
                    {
                        if (thug.m_NavAgent.enabled)
                            throw new InvalidDataException("The alley agent must wait for NPCThug.Start.");
                        PathBetween(thug.m_SpawnPoint, thug.m_FightPoint);
                        PathBetween(thug.m_FightPoint, thug.m_ExitPoint);
                        guards++;
                    }
                    rooms++;
                    spawns += points.Length;
                    entries += walks;
                    taxis += cabs.Length;
                    file.WriteLine($"{scene.name}\t{triangles}\t{points.Length}\t{walks}\t{cabs.Length}");
                }
                finally
                {
                    if (instance.valid)
                        instance.Remove();
                    UnityEngine.Object.DestroyImmediate(data);
                }
            }
            string result = $"Larry navigation: {rooms} rooms, {spawns} spawns, {entries} walks, {taxis} taxi stops, {doors} casino doors, {guards} alley NPCs.";
            if (rooms != 27 || spawns != 125 || entries != 42 || taxis != 5 || doors != 1 || guards != 1)
                throw new InvalidDataException(result);
            Debug.Log(result);
        }

        private static Vector3 Sample(GameObject marker, float radius = 1.25f)
        {
            if (!NavMesh.SamplePosition(marker.transform.position, out var hit, radius, NavMesh.AllAreas))
                throw new InvalidDataException($"Off mesh in {marker.scene.name}: {marker.name}.");
            return hit.position;
        }

        private static void PathBetween(GameObject start, GameObject end, float radius = 1.25f)
        {
            var path = new NavMeshPath();
            if (!NavMesh.CalculatePath(Sample(start, radius), Sample(end), NavMesh.AllAreas, path)
                || path.status != NavMeshPathStatus.PathComplete)
                throw new InvalidDataException($"No route in {start.scene.name}: {start.name} to {end.name}.");
        }
    }
}
