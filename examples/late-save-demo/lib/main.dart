// A notes app with one bug on purpose: a late save closes whatever screen is open by then.
// Build with --dart-define=FIXED=true for the correct version.
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';

const fixed = bool.fromEnvironment('FIXED');
final api = 'http://${Platform.isAndroid ? '10.0.2.2' : 'localhost'}:8899/notes';

Future<List<String>> request(String method, [Object? body]) async {
  final client = HttpClient();
  try {
    final req = await client.openUrl(method, Uri.parse(api));
    if (body != null) {
      req.headers.contentType = ContentType.json;
      req.write(jsonEncode(body));
    }
    final res = await req.close();
    return (jsonDecode(await utf8.decodeStream(res)) as List).cast<String>();
  } finally {
    client.close();
  }
}

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  SemanticsBinding.instance.ensureSemantics(); // lets the tester read the controls
  runApp(MaterialApp(title: 'Late save', theme: ThemeData(platform: TargetPlatform.iOS), home: const NotesPage()));
}

class NotesPage extends StatefulWidget {
  const NotesPage({super.key});
  @override
  State<NotesPage> createState() => _NotesPageState();
}

class _NotesPageState extends State<NotesPage> {
  List<String> notes = [];

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    final loaded = await request('GET');
    if (mounted) setState(() => notes = loaded);
  }

  Future<void> open(Widget page) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => page));
    await load();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Notes')),
        body: ListView(children: [
          ListTile(title: const Text('New note'), leading: const Icon(Icons.add), onTap: () => open(const EditPage())),
          for (final n in notes) ListTile(title: Text(n), onTap: () => open(DetailPage(n))),
        ]),
      );
}

class DetailPage extends StatelessWidget {
  const DetailPage(this.note, {super.key});
  final String note;
  @override
  Widget build(BuildContext context) =>
      Scaffold(appBar: AppBar(title: const Text('Note details')), body: Center(child: Text(note)));
}

class EditPage extends StatefulWidget {
  const EditPage({super.key});
  @override
  State<EditPage> createState() => _EditPageState();
}

class _EditPageState extends State<EditPage> {
  final text = TextEditingController(text: 'Water the plants');
  bool saving = false;

  @override
  void dispose() {
    text.dispose();
    super.dispose();
  }

  Future<void> save() async {
    final navigator = Navigator.of(context);
    final route = ModalRoute.of(context)!;
    setState(() => saving = true);
    await request('POST', {'text': text.text});
    // The bug: this closes the top screen, which is no longer this one if the user has left.
    if (!fixed || route.isCurrent) navigator.pop();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Edit note')),
        body: Column(children: [
          Padding(padding: const EdgeInsets.all(16), child: TextField(controller: text)),
          FilledButton(onPressed: saving ? null : save, child: Text(saving ? 'Saving...' : 'Save')),
        ]),
      );
}
