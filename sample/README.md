# Demo content

Everything in this folder was written for this repository (original text, not from any course).

Try the pipeline without any lecture slides:

```
copy sample\facts\*.json facts\          (Windows)   |   cp sample/facts/*.json facts/   (Linux/macOS)
copy sample\curriculum_demo.json .         (Windows)   |   cp sample/curriculum_demo.json .
python make_short.py demo_feedback_loop
```

Or ingest the demo PDF the same way you would a real lecture: `python ingest_lecture.py sample/demo_lecture.pdf demo --series "Demo"`.
