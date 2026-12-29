---
sidebar_position: 2
---

# Your first sound

The app is [running](install.md) and `http://127.0.0.1:5773` is open. It has no model yet, because none
is downloaded before you accepted its licence.

## 1. Get a model

1. Open **Models**. MOSS-SoundEffect v2.0 makes sound effects (11 GB), ACE-Step 1.5 XL turbo makes music
   (30 GB). Start with the smaller one.
2. Press **Read the licence**, read it and accept it. The **Download** button appears.
3. Press **Download**. Every file is checked when it has arrived; then the model says **Installed**. You
   can close the page meanwhile.

The same from a terminal: `scripts/download-models.sh`, as on
[the model store](../operations/models.md#getting-a-model).

## 2. Describe it

Open **Make**, choose **Sound effect** and write what is heard, in the order in which it is heard:

> An old wooden door creaks open slowly, then slams shut

Set the length to 6 seconds and press **Make**.

## 3. Wait once

The job says what it waits for. The very first sound effect takes several minutes, because the model
compiles itself for your card; the result is kept. After that, on an RTX A6000:

| | The model was not loaded | It still is |
| --- | --- | --- |
| Sound effect, any length | two to four minutes | 15 to 25 seconds |
| Music, 30 seconds long | two to four minutes | a few seconds |

A model stays on the card for five minutes after its last job, so the second try is quick.

## 4. Listen and keep it

Play it on the page and press **Save** for the file. Below the player are the model, its licence, the
measured length and loudness, and the seed. The same words, options and seed give music the same result
again; another seed gives another take. **Variants** makes up to four takes in one job.

## Words that help

- **One scene.** "Footsteps on dry leaves, slow and close" works better than a list of five sounds.
- **Say near or far, and where:** close, distant, in a large hall, outdoors.
- **For music, name instruments, mood and style,** and put the tempo in its own field, not in the words.
  A tempo is a wish: at 90 BPM the model often misses it, at 120 and 140 it seldom does.
- **Too long is wasteful for effects:** a short sound takes as long to make as one of 30 seconds.
