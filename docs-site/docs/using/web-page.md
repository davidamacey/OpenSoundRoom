---
sidebar_position: 2
---

# The web page

The page is served on port 5773. Its server holds the API token, so the browser never sees it. There is no
sign-in until you set a [household passphrase](../getting-started/install.md#open-it-from-other-devices);
then the page asks for it and **Sign out** is in the sidebar. See
[security](../architecture/security.md).

## Make

![A sound effect and a piece of music are described, made and played on the Make page](/img/make-a-sound.gif)

1. Choose **Music** or **Sound effect** and describe the sound.
2. Set the length, the number of variants and the file type. Only the controls the chosen model has are
   shown: tempo and key for a model that takes them, lyrics and the seed under **Advanced**. With the
   lyrics left empty, music is instrumental.
3. Press **Make**. The job appears under **Latest sounds** and updates by itself. A waiting job says why
   it waits, and can be cancelled. A finished one has a player, a **Save** link, the model, its licence,
   what was measured in the file and what was asked for.

A refusal, such as a full queue, is shown above the form.

## History

Every job, newest first, with filters for the kind and the state. **Show older** reads the next page.
**Delete** removes an ended job with its prompt and its files, after asking.

`/history?job=<job id>` opens one job at the top of the page, however old it is. Other apps link to a
job this way.

**Drafts** lists the sounds that were prepared and wait for a yes.

## A draft

A chat or another program may prepare a sound and give you a link to `/drafts/<id>`. The page shows
the description, model and options, to change; how long the result will be; and a link back to the
chat when the server knows the chat's address. Nothing is made until you press **Generate**. **Save**
keeps the changes for later, **Discard** drops the draft. After Generate the same address shows the
job and then the player. See [drafts](jobs.md#drafts-prepare-now-approve-on-the-page).

## Models

![The Models page with the licence of a model opened](/img/models.png)

Each model with what it is for, its limits, the size of its download and its licence. A model has no
**Download** button until its licence is accepted: **Read the licence** shows the text and accepts
exactly that text. A changed licence asks again. A download shows its progress and can be cancelled,
and resumed later.

## Settings

The default model for music and for effects, which libraries are searched and their keys, whether NC
and SA licences are listed, and the space the files use. A key can be set or removed, never read back.

## Library

![A search for a thunderstorm in Openverse, each result with its licence and credit](/img/library.png)

Search Openverse or Freesound for music or a sound effect. Nothing is sent before you press
**Search**. Each result has its licence, its creator, the credit line and a preview that is played from
the library's own server only when you press play. **Add** imports it; it then appears under **Added**
and in History, with its credit. NC and SA licences appear only when switched on in Settings. See
[libraries](jobs.md#libraries).

## Without a server behind it

To try the page on made-up services, run the [fake API](../development/testing.md#the-fakes).
