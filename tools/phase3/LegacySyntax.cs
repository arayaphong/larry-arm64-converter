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
            Rewrite(Game, "PlayerController", 2, QualifyNavMeshAgent);
            Rewrite(Game, "NPCThug", 1, QualifyNavMeshAgent);
            Rewrite(Game, "VerbOverrideBase", 1, QualifyNavMeshAgent);
            Rewrite(Game, "FB", 1, DisableRemoteFacebookLoader);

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
        {
            string relative = $"{directory}/{type}.cs";
            var root = SyntaxFactory.ParseCompilationUnit(File.ReadAllText(Path.Combine(args[0], relative)));
            if (root.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error))
                throw new InvalidDataException($"Cannot parse {relative}.");
            var cls = root.DescendantNodes().OfType<ClassDeclarationSyntax>().Single(c => c.Identifier.ValueText == type);
            var (updated, count) = rule(root, cls);
            if (count != expected || updated.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error))
                throw new InvalidDataException($"Expected {expected} valid edits in {relative}; got {count}.");
            files.Add(relative, (updated, count));
        }
    }

    private static CSharpCompilation CreateCompilation(string project, string referencesFile, string directory, string assembly,
        Dictionary<string, (CompilationUnitSyntax Root, int Count)> files)
    {
        var trees = Directory.EnumerateFiles(Path.Combine(project, directory), "*.cs", SearchOption.AllDirectories)
            .OrderBy(path => path, StringComparer.Ordinal)
            .Select(path =>
            {
                string relative = Path.GetRelativePath(project, path).Replace('\\', '/');
                return files.TryGetValue(relative, out var changed)
                    ? CSharpSyntaxTree.Create(changed.Root, path: relative)
                    : CSharpSyntaxTree.ParseText(File.ReadAllText(path), path: relative);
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

    private static (CompilationUnitSyntax, int) QualifyNavMeshAgent(CompilationUnitSyntax root, ClassDeclarationSyntax cls)
    {
        var targets = cls.DescendantNodes().OfType<IdentifierNameSyntax>()
            .Where(id => id.Identifier.ValueText == "NavMeshAgent"
                && (id.Parent is VariableDeclarationSyntax declaration && declaration.Type == id
                    || id.Parent is TypeArgumentListSyntax)).ToArray();
        return (root.ReplaceNodes(targets, (original, _) =>
            SyntaxFactory.ParseName("global::UnityEngine.AI.NavMeshAgent").WithTriviaFrom(original)), targets.Length);
    }

    private static (CompilationUnitSyntax, int) DisableRemoteFacebookLoader(CompilationUnitSyntax root,
        ClassDeclarationSyntax cls)
    {
        var loader = cls.Members.OfType<ClassDeclarationSyntax>()
            .Single(type => type.Identifier.ValueText == "RemoteFacebookLoader");
        var method = loader.Members.OfType<MethodDeclarationSyntax>()
            .Single(m => m.Identifier.ValueText == "LoadFacebookClass" && m.Modifiers.Any(SyntaxKind.StaticKeyword)
                && m.ReturnType.ToString() == "IEnumerator" && SyntaxFactory.AreEquivalent(m.ParameterList,
                    SyntaxFactory.ParseParameterList("(string className, LoadedDllCallback callback)")));
        var verify = SyntaxFactory.ParseExpression("Security.LoadAndVerifyAssembly(www.bytes, authTokenWww.text)");
        if (method.Body == null || method.Body.DescendantNodes().OfType<InvocationExpressionSyntax>()
                .Count(call => SyntaxFactory.AreEquivalent(call, verify)) != 1)
            throw new InvalidDataException("Unexpected remote Facebook DLL verification path in FB.cs.");

        // The callback signals success only. End the coroutine before any network or assembly access.
        var unavailable = SyntaxFactory.ParseStatement(
            "{\n\t\t\tglobal::UnityEngine.Debug.LogError(\"Remote Facebook DLL loading is unavailable on Unity 6.\");" +
            "\n\t\t\tyield break;\n\t\t}");
        return (root.ReplaceNode(method.Body, unavailable.WithTriviaFrom(method.Body)), 1);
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
