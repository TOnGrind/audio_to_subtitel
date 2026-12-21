# Projekt: Echtzeit-Untertitel für die Gemeinde

## Ziel
Entwicklung einer ressourcenschonenden Anwendung zur automatischen Generierung von deutschen Live-Untertiteln aus einem kontinuierlichen Mikrofonsignal mittels Deep Learning.

## Rahmenbedingungen
- Älterer Computer in der Gemeinde.
- Ausschließlich CPU-Inferenz, keine GPU vorausgesetzt.
- Möglichst geringe Latenz und CPU-Auslastung.
- Kontinuierliche Spracherkennung.
- Lokale Offline-Verarbeitung bevorzugt.
- Python als vorgeschlagene Programmiersprache.

## Vorgeschlagene Audio-Pipeline
1. Audioaufnahme über Mikrofon oder Mischpult.
2. Mono-Audiosignal mit 16 kHz.
3. Ringbuffer zur kontinuierlichen Audioverarbeitung.
4. Voice Activity Detection (VAD).
5. Trimmen unnötiger Stille.
6. Streaming-ASR-Modell.
7. Kontinuierliche Aktualisierung der Untertitel.

## Zu evaluierende Modelle
- Vosk Small German
- Sherpa-ONNX mit einem deutschen Streaming-Zipformer
- Faster-Whisper Tiny oder Base mit INT8-Quantisierung

Native Streaming-Modelle sind aufgrund der begrenzten Rechenleistung zu bevorzugen, sofern die Erkennungsqualität ausreichend ist.

## Optimierungsansätze
- WebRTC VAD oder Silero VAD
- INT8-Quantisierung
- Asynchrone Audioaufnahme und Inferenz
- Caching des Modellzustands
- Vermeidung redundanter Inferenz
- Sliding Window bei nicht nativen Streaming-Modellen

## Initiale Testparameter
- Sample Rate: 16000 Hz
- Channels: 1
- Window Duration: 1,5 s
- Overlap: 0,5 s
- Pre-Roll: 200 ms
- Post-Roll: 300 ms

Die Parameter sind experimentelle Ausgangswerte und müssen auf der Zielhardware evaluiert werden.

## Evaluation
- End-to-End-Latenz
- Word Error Rate (WER)
- Real-Time Factor (RTF)
- CPU-Auslastung
- RAM-Verbrauch
- Stabilität bei längerem Betrieb
- Erkennungsqualität bei Hall und Hintergrundgeräuschen

## Offene Fragen
- Genaues CPU-Modell
- Verfügbarer Arbeitsspeicher
- Betriebssystem
- Audioeingang
- Darstellung der Untertitel

## Entwicklungsauftrag
Entwickle zunächst einen modularen Proof of Concept. Vergleiche geeignete ASR-Modelle anhand ihrer Performance. Optimiere anschließend die Audio-Pipeline und implementiere eine geeignete Live-Untertitelanzeige.

Vermeide unnötige Abhängigkeiten und rechenintensive Verarbeitungsschritte. Dokumentiere technische Entscheidungen und Messergebnisse.