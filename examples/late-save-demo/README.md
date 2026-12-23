# Late-save demo

A small Flutter notes app with one bug on purpose: tap Save, go back, open another note, and the late answer
closes the note you are reading. It shows what `device.py leave` and `slow_proxy.py` are for.

```bash
cd examples/late-save-demo
flutter create . --platforms ios,android        # makes the platform folders (ignored by git)
python3 server.py &                             # the notes server, port 8898
python3 ../../skills/persona-tester/scripts/slow_proxy.py --to http://localhost:8898 --match /notes
flutter run                                     # in another terminal
```

By hand: New note, Save, back at once, open "Buy milk", wait 8 seconds. The note closes by itself.
With `flutter run --dart-define=FIXED=true` it stays open. Start the proxy with `--delay 0` and the bug hides
again, which is why normal testing misses it.

The fix is in `lib/main.dart`: close the screen only if it is still the one on top.
