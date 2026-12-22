using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

internal static class LegacySyntax
{
    private const string Firstpass = "Assets/Plugins/Assembly-CSharp-firstpass";
    private const string UnityScript = "Assets/Scripts/Assembly-UnityScript";
    private const string Game = "Assets/Scripts/Assembly-CSharp";

    private static void Main(string[] args)
    {
        if (args.Length != 4 || (args[3] != "dependencies" && args[3] != "main")
            || Directory.Exists(args[1]) != (args[3] == "main"))
            throw new ArgumentException("Expected an audited project, private overlay, compiler references and migration stage.");

        var files = new Dictionary<string, (CompilationUnitSyntax Root, int Count)>();
        if (args[3] == "dependencies")
            RewriteDependencies();
        else
            RewriteGame();

        foreach (var (relative, (root, count)) in files.OrderBy(entry => entry.Key, StringComparer.Ordinal))
        {
            string path = Path.Combine(args[1], relative);
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            using var output = new StreamWriter(File.Open(path, FileMode.CreateNew));
            output.Write(root.ToFullString());
            Console.WriteLine($"{relative}: {count} syntax edits");
        }

        void RewriteDependencies()
        {
            foreach (var (type, count) in new (string, int)[]
            {
                ("UIListItem", 4), ("UIScrollList", 3), ("AutoSpriteControlBase", 3), ("AutoSpriteBase", 5),
                ("ControlBase", 3), ("UIPanelBase", 3), ("UIPanelManager", 3), ("UIVirtualScreen", 3),
                ("UIRadioBtn", 1), ("UIRadioBtn3D", 1),
            })
                Rewrite(Firstpass, type, count, (root, cls) =>
                {
                    var members = cls.Members.Where(member => member switch
                    {
                        MethodDeclarationSyntax m => IsExplicitVirtual(m.ExplicitInterfaceSpecifier, m.Modifiers),
                        PropertyDeclarationSyntax p => IsExplicitVirtual(p.ExplicitInterfaceSpecifier, p.Modifiers),
                        _ => false,
                    }).ToArray();
                    return (root.ReplaceNodes(members, (original, current) => current switch
                    {
                        MethodDeclarationSyntax m => m.WithModifiers(WithoutVirtual(m.Modifiers))
                            .WithLeadingTrivia(original.GetLeadingTrivia()),
                        PropertyDeclarationSyntax p => p.WithModifiers(WithoutVirtual(p.Modifiers))
                            .WithLeadingTrivia(original.GetLeadingTrivia()),
                        _ => throw new InvalidDataException("Unexpected explicit interface declaration."),
                    }), members.Length);
                });

            Rewrite(Firstpass, "UIManager", 4, RestorePointerInput);
            Rewrite(Firstpass, "SpriteRoot", 3, DetachSharedMesh);
            Rewrite(Firstpass, "SpriteText", 3, DetachSharedMesh);
            RewriteFile(Firstpass + "/UniShare", "PlatformType", 2, root =>
            {
                var platforms = root.DescendantNodes().OfType<EnumDeclarationSyntax>()
                    .Single(e => e.Identifier.ValueText == "PlatformType");
                // Keep the explicit numeric values of the remaining serialized providers.
                return Remove(root, platforms.Members.Where(m => IsRemovedProvider(m.Identifier.ValueText)));
            });
            Rewrite(Firstpass + "/UniShare", "OAuth", 12, (root, cls) => Remove(root,
                cls.Members.OfType<FieldDeclarationSyntax>().Where(f =>
                    f.Declaration.Variables.Single().Identifier.ValueText.Split('_').Last() is "FACEBOOK" or "TWITTER"),
                cls.DescendantNodes().OfType<SwitchSectionSyntax>().Where(s =>
                    s.Labels.Single() is CaseSwitchLabelSyntax { Value: MemberAccessExpressionSyntax value }
                    && IsRemovedProvider(value.Name.Identifier.ValueText))));
            Rewrite(Firstpass, "Linkedin", 1, (root, cls) =>
            {
                // The legacy LinkedIn success callback incorrectly reports the Twitter provider.
                var wrong = cls.DescendantNodes().OfType<MemberAccessExpressionSyntax>()
                    .Single(e => e.ToString() == "PlatformType.PLATFORM_TWITTER");
                return (root.ReplaceNode(wrong, RenameMember(wrong, "PLATFORM_LINKEDIN")), 1);
            });
            Rewrite(UnityScript, "AnimatedTextureUV", 2, (root, cls) =>
                ComponentProperty(root, cls, "renderer", "material", "Renderer"));
            Rewrite(UnityScript, "AnimateLight", 1, (root, cls) =>
                ComponentProperty(root, cls, "light", "intensity", "Light"));
            RewriteAssetBundle(Firstpass);

            var compilation = CreateCompilation(args[0], args[2], Firstpass, "Assembly-CSharp-firstpass", files);
            RewriteBoundMembers(compilation, files, new()
            {
                [("UnityEngine.Component", "collider")] = (e => GetComponent(e, "Collider"), 94),
                [("UnityEngine.Component", "renderer")] = (e => GetComponent(e, "Renderer"), 26),
                [("UnityEngine.GameObject", "renderer")] = (e => GetComponent(e, "Renderer"), 5),
                [("UnityEngine.GameObject", "animation")] = (e => GetComponent(e, "Animation"), 5),
                [("UnityEngine.Camera", "mainCamera")] = (e => RenameMember(e, "main"), 4),
            });
            RemoveRetiredColliderSetting(compilation, files);
        }

        void RewriteGame()
        {
            Rewrite(Game, "PlayerController", 12, (root, cls) =>
            {
                // Stop keeps the agent paused across subsequent SetDestination calls in Unity 6.
                // Cancel only the interrupted walk so the next click can start a new route.
                var (updated, count) = QualifyNavMeshAgent(root, cls);
                var cancel = updated.DescendantNodes().OfType<MethodDeclarationSyntax>()
                    .Single(m => m.Identifier.ValueText == "CancelInteraction");
                var stop = cancel.DescendantNodes().OfType<InvocationExpressionSyntax>()
                    .Single(call => call.ToString() == "m_LarryNavAgent.Stop()");
                updated = updated.ReplaceNode(stop, SyntaxFactory.ParseExpression("m_LarryNavAgent.ResetPath()")
                    .WithTriviaFrom(stop));
                var (result, walks) = ResumePlayerWalks(updated);
                return (result, count + 1 + walks);
            });
            Rewrite(Game, "NPCThug", 1, QualifyNavMeshAgent);
            Rewrite(Game, "VerbOverrideBase", 1, QualifyNavMeshAgent);
            Rewrite(Game, "MainMenu", 18, RemoveMenuSharing);
            Rewrite(Game, "TutorialScene", 3, GuardOptionalNarration);
            Rewrite(Game, "SaveLoadMenu", 6, UploadSaveThumbnail);
            Rewrite(Game, "GameVariables", 1, PreservePlayerSession);
            Rewrite(Game, "GameMenu", 1, (root, cls) => Remove(root,
                cls.DescendantNodes().OfType<ExpressionStatementSyntax>().Where(s =>
                    s.Expression is InvocationExpressionSyntax call && call.Expression.ToString() == "PlayerPrefs.SetInt"
                    && call.ArgumentList.Arguments.First().Expression is LiteralExpressionSyntax key
                    && key.Token.ValueText == "FBConnected")));
            // Billing and Google Play still rely on the singleton's original connectivity check.
            Rewrite(Game, "SocialManager", 16, (root, cls) => Remove(root,
                cls.Members.Where(m => MemberName(m) is not ("instance" or "Awake" or "IsInternetConnected"))));
            Rewrite(Game, "AchievementPanel", 25, RemoveShareControls);
            Rewrite(Game, "AchievementsManager", 45, RetainLocalNotification);
            Rewrite(Game, "InGamePointsManager", 1, RetainLocalNotification);

            foreach (var (type, field) in new[]
            {
                ("SampleFoursquare", "debugText"), ("WeixinSampleCode", "displayText"), ("SampleGooglePlus", "debugText"),
            })
                Rewrite(Game, type, 1, (root, cls) => MigrateSampleText(root, cls, field));

            Rewrite(Game + "/GooglePlayGames", "PlayGamesPlatform", 1, (root, cls) =>
                AddSocialOverload(root, cls, "ISocialPlatform", "(ILocalUser unused, Action<bool> callback)",
                    "\n\t\tvoid global::UnityEngine.SocialPlatforms.ISocialPlatform.Authenticate(" +
                    "global::UnityEngine.SocialPlatforms.ILocalUser user, global::System.Action<bool, string> callback)\n\t\t{\n" +
                    "\t\t\tAuthenticate(user, callback == null ? null : " +
                    "success => callback(success, success ? null : \"Legacy Play Games authentication failed without an error message.\"));\n" +
                    "\t\t}\n"));
            Rewrite(Game + "/GooglePlayGames", "PlayGamesLocalUser", 1, (root, cls) =>
                AddSocialOverload(root, cls, "ILocalUser", "(Action<bool> callback)",
                    "\n\t\tvoid global::UnityEngine.SocialPlatforms.ILocalUser.Authenticate(global::System.Action<bool, string> callback)\n\t\t{\n" +
                    "\t\t\t((global::UnityEngine.SocialPlatforms.ISocialPlatform)mPlatform).Authenticate(this, callback);\n" +
                    "\t\t}\n"));
            RewriteAssetBundle(Game);

            var compilation = CreateCompilation(args[0], args[2], Game, "Assembly-CSharp", files);
            RewriteBoundMembers(compilation, files, new()
            {
                [("UnityEngine.GameObject", "renderer")] = (e => GetComponent(e, "Renderer"), 71),
                [("UnityEngine.Component", "renderer")] = (e => GetComponent(e, "Renderer"), 41),
                [("UnityEngine.Component", "animation")] = (e => GetComponent(e, "Animation"), 15),
                [("UnityEngine.Component", "audio")] = (e => GetComponent(e, "AudioSource"), 5),
                [("UnityEngine.AudioSource", "pan")] = (e => RenameMember(e, "panStereo"), 3),
                [("UnityEngine.Screen", "showCursor")] = (e => ReplaceStaticMember(e, "UnityEngine.Cursor.visible"), 2),
                [("UnityEngine.GameObject", "collider")] = (e => GetComponent(e, "Collider"), 2),
                [("UnityEngine.Component", "collider")] = (e => GetComponent(e, "Collider"), 2),
                [("UnityEngine.Camera", "mainCamera")] = (e => RenameMember(e, "main"), 1),
                [("UnityEngine.Application", "CaptureScreenshot")] =
                    (e => ReplaceStaticMember(e, "UnityEngine.ScreenCapture.CaptureScreenshot"), 1),
            }, expectedLogger: 334);
        }

        void RewriteAssetBundle(string directory)
        {
            Rewrite(directory + "/HTTP", "Response", 1, (root, cls) =>
            {
                if (!root.DescendantNodes().OfType<UsingDirectiveSyntax>().Any(u => u.Name.ToString() == "UnityEngine"))
                    throw new InvalidDataException("Expected the UnityEngine AssetBundle API.");
                var legacy = cls.DescendantNodes().OfType<InvocationExpressionSyntax>()
                    .Select(call => call.Expression).OfType<MemberAccessExpressionSyntax>()
                    .Where(access => access.Expression is IdentifierNameSyntax id && id.Identifier.ValueText == "AssetBundle"
                        && access.Name.Identifier.ValueText == "CreateFromMemory"
                        && access.Parent is InvocationExpressionSyntax call && call.ArgumentList.Arguments.Count == 1
                        && call.Parent is ReturnStatementSyntax).ToArray();
                return (root.ReplaceNodes(legacy, (original, current) =>
                    current.WithName(SyntaxFactory.IdentifierName("LoadFromMemoryAsync").WithTriviaFrom(original.Name))),
                    legacy.Length);
            });
        }

        void Rewrite(string directory, string type, int expected,
            Func<CompilationUnitSyntax, ClassDeclarationSyntax, (CompilationUnitSyntax Root, int Count)> rule)
            => RewriteFile(directory, type, expected, root => rule(root,
                root.DescendantNodes().OfType<ClassDeclarationSyntax>().Single(c => c.Identifier.ValueText == type)));

        void RewriteFile(string directory, string type, int expected,
            Func<CompilationUnitSyntax, (CompilationUnitSyntax Root, int Count)> rule)
        {
            string relative = $"{directory}/{type}.cs";
            var root = SyntaxFactory.ParseCompilationUnit(File.ReadAllText(Path.Combine(args[0], relative)));
            if (root.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error))
                throw new InvalidDataException($"Cannot parse {relative}.");
            var (updated, count) = rule(root);
            if (count != expected || updated.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error))
                throw new InvalidDataException($"Expected {expected} valid edits in {relative}; got {count}.");
            files.Add(relative, (updated, count));
        }
    }

    private static CSharpCompilation CreateCompilation(string project, string referencesFile, string directory, string assembly,
        Dictionary<string, (CompilationUnitSyntax Root, int Count)> files)
    {
        // Resolve symbols against exactly the sources the compiler will see, without excluded SDKs.
        var inventory = Path.Combine(Path.GetDirectoryName(referencesFile)!, "source-inventory.txt");
        var trees = File.ReadLines(inventory)
            .Where(path => path.StartsWith(directory + "/", StringComparison.Ordinal))
            .OrderBy(path => path, StringComparer.Ordinal)
            .Select(relative =>
            {
                return files.TryGetValue(relative, out var changed)
                    ? CSharpSyntaxTree.Create(changed.Root, path: relative)
                    : CSharpSyntaxTree.ParseText(File.ReadAllText(Path.Combine(project, relative)), path: relative);
            });
        var references = File.ReadLines(referencesFile).Select(path => MetadataReference.CreateFromFile(path));
        return CSharpCompilation.Create(assembly, trees, references,
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary));
    }

    private static void RewriteBoundMembers(CSharpCompilation compilation,
        Dictionary<string, (CompilationUnitSyntax Root, int Count)> files,
        Dictionary<(string Owner, string Member), (Func<ExpressionSyntax, ExpressionSyntax> Replace, int Count)> expected,
        int expectedLogger = 0)
    {
        const string logger = "GooglePlayGames.OurUtils.Logger";
        const string unityLogger = "UnityEngine.Logger";
        var counts = expected.Keys.ToDictionary(key => key, _ => 0);
        int loggerCount = 0;
        var diagnostics = compilation.GetDiagnostics().Where(d => d.Location.IsInSource && d.Id is "CS0619" or "CS0104");
        foreach (var group in diagnostics.GroupBy(d => d.Location.SourceTree!))
        {
            var root = (CompilationUnitSyntax)group.Key.GetRoot();
            var model = compilation.GetSemanticModel(group.Key);
            var targets = new Dictionary<ExpressionSyntax, Func<ExpressionSyntax, ExpressionSyntax>>();
            foreach (var diagnostic in group)
            {
                var span = diagnostic.Location.SourceSpan;
                var location = root.FindNode(span, getInnermostNodeForTie: true);
                if (diagnostic.Id == "CS0104")
                {
                    if (location is IdentifierNameSyntax name && name.Identifier.ValueText == "Logger"
                        && model.GetSymbolInfo(name).CandidateSymbols.Select(symbol => symbol.ToDisplayString())
                            .ToHashSet().SetEquals(new[] { logger, unityLogger }))
                    {
                        targets.Add(name, e => SyntaxFactory.ParseExpression($"global::{logger}").WithTriviaFrom(e));
                        loggerCount++;
                    }
                    continue;
                }
                var id = location.DescendantNodesAndSelf().OfType<IdentifierNameSyntax>()
                    .LastOrDefault(node => expected.Keys.Any(key => key.Member == node.Identifier.ValueText));
                if (id == null)
                    continue;
                var symbol = model.GetSymbolInfo(id).Symbol;
                if (symbol is not (IPropertySymbol or IMethodSymbol))
                    continue;
                var key = (symbol.ContainingType.ToDisplayString(), symbol.Name);
                if (!expected.TryGetValue(key, out var rule))
                    continue;
                ExpressionSyntax access = id.Parent is MemberAccessExpressionSyntax member && member.Name == id ? member : id;
                targets.Add(access, rule.Replace);
                counts[key]++;
            }
            if (targets.Count == 0)
                continue;
            var updated = root.ReplaceNodes(targets.Keys, (original, current) => targets[original](current));
            if (updated.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error))
                throw new InvalidDataException($"Invalid member migration in {group.Key.FilePath}.");
            files.TryGetValue(group.Key.FilePath, out var prior);
            files[group.Key.FilePath] = (updated, prior.Count + targets.Count);
        }
        foreach (var (key, rule) in expected)
            if (counts[key] != rule.Count)
                throw new InvalidDataException($"Expected {rule.Count} matched references to {key}, got {counts[key]}.");
        if (loggerCount != expectedLogger)
            throw new InvalidDataException($"Expected {expectedLogger} ambiguous legacy Logger bindings, got {loggerCount}.");
        Console.WriteLine($"{compilation.AssemblyName}: {counts.Values.Sum()} obsolete API and {loggerCount} Logger bindings");
    }

    private static void RemoveRetiredColliderSetting(CSharpCompilation compilation,
        Dictionary<string, (CompilationUnitSyntax Root, int Count)> files)
    {
        foreach (var type in new[] { "ControlBase", "AutoSpriteControlBase" })
        {
            string path = $"{Firstpass}/{type}.cs";
            var tree = compilation.SyntaxTrees.Single(candidate => candidate.FilePath == path);
            var model = compilation.GetSemanticModel(tree);
            var old = (CompilationUnitSyntax)tree.GetRoot();
            var assignment = old.DescendantNodes().OfType<AssignmentExpressionSyntax>()
                .Single(node => node.IsKind(SyntaxKind.SimpleAssignmentExpression)
                    && IsOldSmoothingSetting(node.Left) && IsOldSmoothingSetting(node.Right));
            if (assignment.Parent is not ExpressionStatementSyntax)
                throw new InvalidDataException($"Expected a standalone collider setting copy in {path}.");
            var (current, count) = files[path];
            var obsolete = current.DescendantNodes().OfType<ExpressionStatementSyntax>()
                .Single(stmt => SyntaxFactory.AreEquivalent(stmt, assignment.Parent));
            // PhysX 3 removed the switch and handles this case without a per-collider setting.
            files[path] = ((CompilationUnitSyntax)current.RemoveNode(obsolete, SyntaxRemoveOptions.KeepExteriorTrivia)!, count + 1);

            bool IsOldSmoothingSetting(ExpressionSyntax node)
                => node is MemberAccessExpressionSyntax access && access.Name.Identifier.ValueText == "smoothSphereCollisions"
                    && access.Expression is IdentifierNameSyntax id
                    && model.GetTypeInfo(id).Type?.ToDisplayString() == "UnityEngine.MeshCollider";
        }
    }

    private static ExpressionSyntax RenameMember(ExpressionSyntax expression, string name)
        => expression is MemberAccessExpressionSyntax access
            ? access.WithName(SyntaxFactory.IdentifierName(name).WithTriviaFrom(access.Name))
            : throw new InvalidDataException($"Expected an explicit member receiver for {name}.");

    private static ExpressionSyntax ReplaceStaticMember(ExpressionSyntax expression, string member)
        => expression is MemberAccessExpressionSyntax
            ? SyntaxFactory.ParseExpression($"global::{member}").WithTriviaFrom(expression)
            : throw new InvalidDataException($"Expected an explicit static receiver for {member}.");

    private static ExpressionSyntax GetComponent(ExpressionSyntax expression, string type)
    {
        var name = (SimpleNameSyntax)SyntaxFactory.ParseName($"GetComponent<global::UnityEngine.{type}>");
        var receiver = expression is MemberAccessExpressionSyntax access
            ? access.WithName(name.WithTriviaFrom(access.Name))
            : (ExpressionSyntax)name.WithTriviaFrom(expression);
        return SyntaxFactory.InvocationExpression(receiver.WithoutTrailingTrivia()).WithTrailingTrivia(expression.GetTrailingTrivia());
    }

    private static bool IsExplicitVirtual(ExplicitInterfaceSpecifierSyntax? specifier, SyntaxTokenList modifiers)
        => specifier != null && modifiers.Any(SyntaxKind.VirtualKeyword);

    private static SyntaxTokenList WithoutVirtual(SyntaxTokenList modifiers)
    {
        var token = modifiers.Single(t => t.IsKind(SyntaxKind.VirtualKeyword));
        if (token.TrailingTrivia.Any(t => !t.IsKind(SyntaxKind.WhitespaceTrivia)))
            throw new InvalidDataException("Unexpected trivia after an audited virtual modifier.");
        return modifiers.Remove(token);
    }

    private static (CompilationUnitSyntax, int) ComponentProperty(CompilationUnitSyntax root,
        ClassDeclarationSyntax cls, string alias, string member, string component)
    {
        var targets = cls.DescendantNodes().OfType<MemberAccessExpressionSyntax>()
            .Where(m => m.Expression is IdentifierNameSyntax id && id.Identifier.ValueText == alias
                && m.Name.Identifier.ValueText == member)
            .Select(m => m.Expression).ToArray();
        return (root.ReplaceNodes(targets, (original, _) =>
            SyntaxFactory.ParseExpression($"GetComponent<{component}>()").WithTriviaFrom(original)), targets.Length);
    }

    private static (CompilationUnitSyntax, int) DetachSharedMesh(CompilationUnitSyntax root, ClassDeclarationSyntax cls)
    {
        // The initial sharedMesh belongs to the scene or another sprite. Keep Awake's
        // detach and Delete's cleanup of the new runtime mesh, even on non-clones.
        var methods = cls.Members.OfType<MethodDeclarationSyntax>();
        var awake = methods.Single(m => m.Identifier.ValueText == "Awake");
        var read = SyntaxFactory.ParseStatement("oldMesh = meshFilter.sharedMesh;");
        var capture = awake.DescendantNodes().OfType<ExpressionStatementSyntax>()
            .Single(s => SyntaxFactory.AreEquivalent(s, read));
        var block = (BlockSyntax)capture.Parent!;
        var next = block.Statements.IndexOf(capture) + 1;
        if (next >= block.Statements.Count || !SyntaxFactory.AreEquivalent(block.Statements[next],
                SyntaxFactory.ParseStatement("meshFilter.sharedMesh = null;")))
            throw new InvalidDataException($"Expected shared mesh detachment in {cls.Identifier}.");

        var field = cls.Members.OfType<FieldDeclarationSyntax>().Single(f => MemberName(f) == "oldMesh");
        var (clean, count) = Remove(root, new SyntaxNode[] { field, capture });
        bool sprite = cls.Identifier.ValueText == "SpriteRoot";
        const string destroy = "UnityEngine.Object.Destroy(oldMesh);";
        var legacy = SyntaxFactory.ParseStatement(sprite
            ? "if (!managed) { if (Application.isPlaying) { if (!isClone) { " + destroy +
              " } oldMesh = null; } } else if (m_spriteMesh != null) { Init(); }"
            : "if (!isClone && Application.isPlaying) { " + destroy + " oldMesh = null; }");
        var start = clean.DescendantNodes().OfType<MethodDeclarationSyntax>().Single(m => m.Identifier.ValueText == "Start");
        var cleanup = start.Body!.Statements.OfType<IfStatementSyntax>()
            .Single(s => SyntaxFactory.AreEquivalent(s, legacy));
        if (!sprite)
            return (clean.RemoveNode(cleanup, SyntaxRemoveOptions.KeepNoTrivia)!, count + 1);

        // Preserve the original else-if body for sprites owned by a SpriteManager.
        var init = (IfStatementSyntax)cleanup.Else!.Statement;
        var managed = init.WithCondition(SyntaxFactory.ParseExpression("managed && m_spriteMesh != null"));
        return (clean.ReplaceNode(cleanup, managed.WithTriviaFrom(cleanup)), count + 1);
    }

    private static (CompilationUnitSyntax, int) GuardOptionalNarration(CompilationUnitSyntax root, ClassDeclarationSyntax cls)
    {
        // SubtitlesOnly returns before PlayVoiceOver creates an AudioSource. The
        // confirmation box and scene transition must also work without narration.
        var methods = cls.Members.OfType<MethodDeclarationSyntax>();
        var quit = methods.Single(m => m.Identifier.ValueText == "ConfirmQuit");
        var update = methods.Single(m => m.Identifier.ValueText == "Update");
        var pause = quit.Body!.Statements.Single(s => s.ToString() == "m_VoiceOver.Pause();");
        var resume = update.DescendantNodes().OfType<ExpressionStatementSyntax>()
            .Single(s => s.ToString() == "m_VoiceOver.Play();");
        var fade = update.Body!.Statements.OfType<IfStatementSyntax>()
            .Single(s => s.Condition.ToString() ==
                "GameManager.GetInstance().GetSceneState() == eSceneState.TransitionOut && m_VoiceOver.volume > 0f");
        var edits = new Dictionary<StatementSyntax, StatementSyntax>
        {
            [pause] = SyntaxFactory.ParseStatement("if (m_VoiceOver != null) m_VoiceOver.Pause();"),
            [resume] = SyntaxFactory.ParseStatement("if (m_VoiceOver != null) m_VoiceOver.UnPause();"),
            [fade] = fade.WithCondition(SyntaxFactory.ParseExpression("m_VoiceOver != null && " + fade.Condition)),
        };
        return (root.ReplaceNodes(edits.Keys, (statement, _) => edits[statement].WithTriviaFrom(statement)), edits.Count);
    }

    private static (CompilationUnitSyntax, int) UploadSaveThumbnail(CompilationUnitSyntax root, ClassDeclarationSyntax cls)
    {
        var body = cls.Members.OfType<MethodDeclarationSyntax>()
            .Single(m => m.Identifier.ValueText == "SaveWithImage").Body!;
        var locals = body.Statements.OfType<LocalDeclarationStatementSyntax>()
            .Where(s => s.Declaration.Variables.Single().Identifier.ValueText is "imgPath" or "www").ToArray();
        var updated = body.RemoveNodes(locals, SyntaxRemoveOptions.KeepNoTrivia)!;
        var reloads = updated.DescendantNodes().OfType<MemberAccessExpressionSyntax>()
            .Where(e => e.ToString() == "www.textureNonReadable").ToArray();
        if (locals.Length != 2 || reloads.Length != 2)
            throw new InvalidDataException("Unexpected save thumbnail reloads.");

        // ReadPixels updates CPU memory. Upload before the list draws this texture,
        // and keep the same image for both new and overwritten slots.
        updated = updated.ReplaceNodes(reloads, (e, _) => SyntaxFactory.IdentifierName("saveImage").WithTriviaFrom(e));
        var read = updated.Statements.Single(s => SyntaxFactory.AreEquivalent(s,
            SyntaxFactory.ParseStatement("saveImage.ReadPixels(new Rect(0f, 0f, Screen.width, Screen.height), 0, 0);")));
        updated = updated.WithStatements(updated.Statements.ReplaceRange(read, new StatementSyntax[] {
                SyntaxFactory.ParseStatement("saveImage.ReadPixels(new Rect(0f, 0f, rt.width, rt.height), 0, 0);").WithTriviaFrom(read),
                SyntaxFactory.ParseStatement("saveImage.Apply(false);").WithTriviaFrom(read)
            }));
        return (root.ReplaceNode(body, updated), 2 + locals.Length + reloads.Length);
    }

    private static (CompilationUnitSyntax, int) PreservePlayerSession(CompilationUnitSyntax root, ClassDeclarationSyntax cls)
    {
        var defaults = cls.Members.OfType<MethodDeclarationSyntax>()
            .Single(m => m.Identifier.ValueText == "MakeDefaultVariableList");
        var preference = SyntaxFactory.ParseExpression("PlayerPrefs.GetString(\"GameIsBought\") == \"true\"");
        var read = defaults.Body!.Statements.OfType<IfStatementSyntax>()
            .Single(s => SyntaxFactory.AreEquivalent(s.Condition, preference));
        if (!SyntaxFactory.AreEquivalent(read.Statement, SyntaxFactory.ParseStatement(
                "{ GameManager.GetInstance().LoadGamePurchase(true); }")) ||
            !SyntaxFactory.AreEquivalent(read.Else?.Statement, SyntaxFactory.ParseStatement(
                "{ GameManager.GetInstance().LoadGamePurchase(false); }")))
            throw new InvalidDataException("Unexpected startup preference handling in GameVariables.");

        // Mirror the active session without overwriting it from local preferences.
        var session = SyntaxFactory.ParseStatement(
            "UpdateString(eGameVariable.GameIsBougth, GameManager.GetInstance().IsGamePurchased().ToString().ToLowerInvariant());");
        return (root.ReplaceNode(read, session.WithTriviaFrom(read)), 1);
    }

    private static (CompilationUnitSyntax, int) RestorePointerInput(CompilationUnitSyntax root, ClassDeclarationSyntax cls)
    {
        // The mixed poller only reads touches. Select a poller before allocating slots.
        var methods = cls.Members.OfType<MethodDeclarationSyntax>();
        var poller = methods.Single(m => m.Identifier.ValueText == "PollMouseAndTouchpad");
        if (!SyntaxFactory.AreEquivalent(poller.Body, SyntaxFactory.ParseStatement("{ PollTouchpad(); }")))
            throw new InvalidDataException("Expected the touch-only mixed poller in UIManager.");

        var awake = methods.Single(m => m.Identifier.ValueText == "Awake");
        var original = SyntaxFactory.ParseStatement(
            "if (pointerType == POINTER_TYPE.AUTO_TOUCHPAD && !Application.isEditor) { pointerType = POINTER_TYPE.TOUCHPAD; }");
        var selection = awake.Body!.Statements.Single(s => SyntaxFactory.AreEquivalent(s, original));
        // Desktops can report touch support without a touchscreen. Handhelds
        // can also report a mouse when emulating clicks from touch input.
        var automatic = SyntaxFactory.ParseStatement(
            "if (pointerType == POINTER_TYPE.AUTO_TOUCHPAD)\n" +
            "\t\t{\n\t\t\tbool useTouch = Input.touchSupported && (!Input.mousePresent || SystemInfo.deviceType == DeviceType.Handheld);\n" +
            "\t\t\tpointerType = useTouch ? POINTER_TYPE.TOUCHPAD : POINTER_TYPE.MOUSE;\n\t\t}");
        var updated = root.ReplaceNode(selection, automatic.WithTriviaFrom(selection));

        // Opening and polling the keyboard must use the same capability check.
        var keyboardGuards = updated.DescendantNodes().OfType<IfStatementSyntax>()
            .Where(s => s.Condition.ToString() == "!Application.isEditor" &&
                s.Statement.DescendantNodes().OfType<IdentifierNameSyntax>().Any(id => id.Identifier.ValueText == "iKeyboard"))
            .Select(s => s.Condition).ToArray();
        updated = updated.ReplaceNodes(keyboardGuards, (guard, _) =>
            SyntaxFactory.ParseExpression("TouchScreenKeyboard.isSupported").WithTriviaFrom(guard));

        // Menus such as Lefty's slide in after pausing time. No physics step
        // will move their colliders into place before the next pointer raycast.
        var update = updated.DescendantNodes().OfType<MethodDeclarationSyntax>()
            .Single(m => m.Identifier.ValueText == "Update");
        var dispatch = update.DescendantNodes().OfType<ExpressionStatementSyntax>()
            .Single(s => s.Expression.ToString() == "DispatchInput()");
        var sync = SyntaxFactory.ParseStatement("if (Time.timeScale == 0f) { Physics.SyncTransforms(); }");
        return (updated.InsertNodesBefore(dispatch, new[] { sync.WithTriviaFrom(dispatch) }), 2 + keyboardGuards.Length);
    }

    private static (CompilationUnitSyntax, int) ResumePlayerWalks(CompilationUnitSyntax root)
    {
        var calls = root.DescendantNodes().OfType<InvocationExpressionSyntax>()
            .Where(call => call.Expression.ToString() == "m_LarryNavAgent.SetDestination").ToArray();
        var expected = new[] { "worldPosition", "hitInfo.point", "hitInfo.point", "destObj.transform.position" };
        if (!calls.Select(call => call.ArgumentList.Arguments.Single().ToString()).SequenceEqual(expected))
            throw new InvalidDataException("Unexpected player destinations.");

        var walking = SyntaxFactory.ParseStatement("m_PlayerState = ePlayerState.Walking;");
        foreach (var call in calls)
        {
            if (call.Parent is not ExpressionStatementSyntax { Parent: BlockSyntax block } statement
                || !SyntaxFactory.AreEquivalent(block.Statements.ElementAtOrDefault(block.Statements.IndexOf(statement) - 1), walking))
                throw new InvalidDataException("Unexpected player walk state transition.");
        }
        var updated = root.ReplaceNodes(calls, (call, _) =>
            call.WithExpression(SyntaxFactory.IdentifierName("StartWalk").WithTriviaFrom(call.Expression)));
        var (clean, removed) = Remove(updated, updated.DescendantNodes().OfType<ExpressionStatementSyntax>()
            .Where(s => SyntaxFactory.AreEquivalent(s, walking)));

        // LarryFacing deliberately stops the agent during the action. Resume only
        // when a later player click or scripted walk has requested a valid route.
        var start = SyntaxFactory.ParseMemberDeclaration(
            "\n\tprivate void StartWalk(Vector3 target)\n\t{\n" +
            "\t\tif (m_LarryNavAgent == null || !m_LarryNavAgent.isActiveAndEnabled || !m_LarryNavAgent.isOnNavMesh)\n" +
            "\t\t\treturn;\n" +
            "\t\tif (!m_LarryNavAgent.SetDestination(target))\n\t\t\treturn;\n" +
            "\t\tm_LarryNavAgent.isStopped = false;\n\t\tm_PlayerState = ePlayerState.Walking;\n\t}\n")!;
        var walk = clean.DescendantNodes().OfType<MethodDeclarationSyntax>()
            .Single(m => m.Identifier.ValueText == "WalkToPosition");
        return (clean.InsertNodesBefore(walk, new[] { start }), calls.Length + removed + 1);
    }

    private static (CompilationUnitSyntax, int) QualifyNavMeshAgent(CompilationUnitSyntax root, ClassDeclarationSyntax cls)
    {
        var targets = cls.DescendantNodes().OfType<IdentifierNameSyntax>()
            .Where(id => id.Identifier.ValueText == "NavMeshAgent"
                && (id.Parent is VariableDeclarationSyntax declaration && declaration.Type == id
                    || id.Parent is TypeArgumentListSyntax)).ToArray();
        return (root.ReplaceNodes(targets, (original, _) =>
            SyntaxFactory.ParseName("global::UnityEngine.AI.NavMeshAgent").WithTriviaFrom(original)), targets.Length);
    }

    private static bool IsRemovedProvider(string name)
        => name is "PLATFORM_FACEBOOK" or "PLATFORM_TWITTER";

    private static string MemberName(MemberDeclarationSyntax member) => member switch
    {
        FieldDeclarationSyntax f => f.Declaration.Variables.Single().Identifier.ValueText,
        MethodDeclarationSyntax m => m.Identifier.ValueText,
        _ => "",
    };

    private static (CompilationUnitSyntax, int) Remove(CompilationUnitSyntax root, params IEnumerable<SyntaxNode>[] groups)
    {
        var nodes = groups.SelectMany(group => group).ToArray();
        return (root.RemoveNodes(nodes, SyntaxRemoveOptions.KeepNoTrivia)!, nodes.Length);
    }

    private static (CompilationUnitSyntax, int) RemoveMenuSharing(CompilationUnitSyntax root, ClassDeclarationSyntax cls)
    {
        var members = cls.Members.Where(m => MemberName(m) is
            "m_facebook" or "m_twitter" or "twitterclick" or "m_arrow" or "Facebook" or "Twitter" or "onLogCallBack");
        var statements = cls.Members.OfType<MethodDeclarationSyntax>()
            .Where(m => MemberName(m) is "Awake" or "OnDestroy" or "Start" or "Update" or "checkInternetConnection")
            .SelectMany(m => m.Body!.DescendantNodes().OfType<StatementSyntax>()).ToArray();
        // Preserve the Google callback and its disconnected-state indicator.
        return Remove(root, members,
            statements.OfType<ExpressionStatementSyntax>().Where(s => s.Expression switch
            {
                AssignmentExpressionSyntax assignment => assignment.Left.ToString() == "SocialManager.instance.OnLogCallBack",
                InvocationExpressionSyntax call => call.Expression.ToString() is "newFacebook.I.Init" or "newTwitter.I.Init"
                    || (call.Expression.ToString() is "m_facebook.checkbox.gameObject.SetActive" or "m_twitter.checkbox.gameObject.SetActive"
                        && call.ArgumentList.Arguments.Single().Expression.IsKind(SyntaxKind.FalseLiteralExpression)),
                _ => false,
            }),
            statements.OfType<IfStatementSyntax>().Where(s => s.Condition.ToString() is
                "m_arrow.activeSelf" or "newTwitter.I.isAuthenticated" or "newFacebook.I.isAuthenticated"));
    }

    private static (CompilationUnitSyntax, int) RetainLocalNotification(CompilationUnitSyntax root, ClassDeclarationSyntax cls)
    {
        // Always run the existing local notification path, including deferred display and point saves.
        var branch = cls.DescendantNodes().OfType<IfStatementSyntax>().Single(s =>
            s.Condition.ToString() is "!shareAutomatic" or "!AchievementsManager.GetInstance().shareAutomatic");
        if (branch.Else?.Statement is not BlockSyntax post || post.Statements.Single() is not
            ExpressionStatementSyntax { Expression: InvocationExpressionSyntax call }
            || call.Expression.ToString() != "SocialManager.instance.Share_new")
            throw new InvalidDataException("Unexpected automatic sharing branch.");
        var local = root.ReplaceNode(branch, branch.Statement.WithTriviaFrom(branch));
        var (result, removed) = Remove(local,
            local.DescendantNodes().OfType<FieldDeclarationSyntax>().Where(f =>
                MemberName(f) is "m_achievementShareText" or "shareAutomatic"),
            local.DescendantNodes().OfType<ExpressionStatementSyntax>().Where(s =>
                s.Expression is AssignmentExpressionSyntax a && (a.Left.ToString() is "m_achievementShareText" or "shareAutomatic"
                    || a.Left is ElementAccessExpressionSyntax array && array.Expression.ToString() == "m_achievementShareText")));
        return (result, removed + 1);
    }

    private static (CompilationUnitSyntax, int) RemoveShareControls(CompilationUnitSyntax root, ClassDeclarationSyntax cls)
    {
        var (panel, removed) = Remove(root, cls.Members.Where(m => MemberName(m) is
            "icon_twitter" or "icon_facebook" or "m_PickButton" or "m_ShareButtonText" or "PickShow" or "ShareButtonPressed"
            or "link" or "showUrl" or "current_achievement_int" or "finalPost"));
        var assignments = panel.DescendantNodes().OfType<ExpressionStatementSyntax>().Where(s => s.Expression switch
        {
            AssignmentExpressionSyntax a => a.Left.ToString() is "link" or "current_achievement_int" or "finalPost",
            InvocationExpressionSyntax call => call.Expression.ToString() is "icon_twitter.SetActive" or "icon_facebook.SetActive",
            _ => false,
        });
        var (clean, count) = Remove(panel, assignments);
        var branches = clean.DescendantNodes().OfType<IfStatementSyntax>().Where(s =>
            s.Condition.ToString() == "!newTwitter.I.isAuthenticated && !newFacebook.I.isAuthenticated").ToArray();
        // Keep the original localized dismiss button on both the score and achievement popups.
        var local = clean.ReplaceNodes(branches, (branch, _) =>
        {
            var keep = ((BlockSyntax)branch.Statement).Statements.OfType<ExpressionStatementSyntax>()
                .Where(s => s.Expression is AssignmentExpressionSyntax a && a.Left.ToString() == "m_NotNowButtonText.Text")
                .ToArray();
            if (keep.Length != 2)
                throw new InvalidDataException("Unexpected achievement dismiss label.");
            return ((BlockSyntax)branch.Statement).WithStatements(SyntaxFactory.List<StatementSyntax>(keep))
                .WithTriviaFrom(branch);
        });
        var text = local.DescendantTokens().Where(t => t.IsKind(SyntaxKind.IdentifierToken) && t.ValueText == "shareText").ToArray();
        return (local.ReplaceTokens(text, (token, _) => SyntaxFactory.Identifier("scoreText").WithTriviaFrom(token)),
            removed + count + branches.Length + text.Length);
    }

    private static (CompilationUnitSyntax, int) MigrateSampleText(CompilationUnitSyntax root,
        ClassDeclarationSyntax cls, string name)
    {
        var fields = cls.Members.OfType<FieldDeclarationSyntax>().Where(field =>
            field.Declaration.Type is IdentifierNameSyntax id && id.Identifier.ValueText == "GUIText"
            && field.Declaration.Variables.Count == 1
            && field.Declaration.Variables[0].Identifier.ValueText == name).ToArray();
        return (root.ReplaceNodes(fields.Select(field => field.Declaration.Type), (original, _) =>
            SyntaxFactory.ParseTypeName("global::UnityEngine.UI.Text").WithTriviaFrom(original)), fields.Length);
    }

    private static (CompilationUnitSyntax, int) AddSocialOverload(CompilationUnitSyntax root,
        ClassDeclarationSyntax cls, string interfaceName, string oldParameters, string replacement)
    {
        if (cls.BaseList?.Types.Any(type => type.Type is IdentifierNameSyntax id
                && id.Identifier.ValueText == interfaceName) != true)
            return (root, 0);
        var parameters = SyntaxFactory.ParseParameterList(oldParameters);
        var previous = cls.Members.OfType<MethodDeclarationSyntax>().Single(method =>
            method.ExplicitInterfaceSpecifier == null && method.Identifier.ValueText == "Authenticate"
            && SyntaxFactory.AreEquivalent(method.ParameterList, parameters));
        var overload = SyntaxFactory.ParseMemberDeclaration(replacement)
            ?? throw new InvalidDataException($"Invalid {interfaceName} authentication overload.");
        return (root.ReplaceNode(cls, cls.WithMembers(cls.Members.Insert(cls.Members.IndexOf(previous) + 1, overload))), 1);
    }
}
