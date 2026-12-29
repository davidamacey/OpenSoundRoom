/** All words on the home page. The layout is in src/pages/index.tsx. */

export const hero = {
  title: 'Describe a sound. Get the file.',
  lead: 'OpenSoundRoom makes music and sound effects on your own graphics card. Every file keeps the model, the seed and the licence it came from.',
  primary: {label: 'Install it', to: '/docs/getting-started/install'},
  secondary: {label: 'Make your first sound', to: '/docs/getting-started/first-sound'},
};

export const watch = {
  heading: 'One page, from sentence to file',
  picture: {
    src: '/img/make-a-sound.gif',
    still: '/img/make-a-sound.png',
    alt: 'The Make page: a sound effect is described, waits for the card, is made and played; then a piece of music with a tempo',
  },
  note: 'Recorded in the running app. The wait for the graphics card is shortened.',
  steps: [
    {title: 'Describe it', text: 'Music or a sound effect, in your own words, with a length. Music also takes a tempo, a key and lyrics.'},
    {title: 'Let the card work', text: 'The job waits for a free card, loads the model and says what it is doing. Cancel it at any time.'},
    {title: 'Listen and save', text: 'Play it, save it as FLAC or WAV, and see what was measured in the file beside what you asked for.'},
  ],
};

export const tasks = {
  heading: 'More than one way to a sound',
  items: [
    {
      title: 'Borrow one, with its credit',
      text: 'Search Openverse or Freesound and add a recording. Its creator, licence and credit line are stored with the file. Nothing is sent before you press Search.',
      link: {label: 'Search the libraries', to: '/docs/using/web-page#library'},
      picture: {
        src: '/img/library.gif',
        still: '/img/library.png',
        alt: 'The Library page: a search for a sound effect lists recordings, each with its licence and credit',
      },
    },
    {
      title: 'Read the licence, then download',
      text: 'A model has no download button until you accepted its licence, and the text you accepted is recorded. Nothing is fetched at install or start.',
      link: {label: 'How models are kept', to: '/docs/operations/models'},
      picture: {
        src: '/img/models.gif',
        still: '/img/models.png',
        alt: 'The Models page: each model with its limits, size and licence, and the licence text opened',
      },
    },
  ],
};

export const promises = {
  heading: 'You will know what you may do with it',
  items: [
    {
      title: 'The licence of that day stays with the file',
      text: 'Model, revision, seed, prompt and licence are written down when the sound is made. A later change to the model list does not rewrite them.',
    },
    {
      title: 'Your words stay on your server',
      text: 'The containers that run the models have no route to the internet, and prompts and lyrics never reach a log.',
    },
    {
      title: 'Loud, and never clipped',
      text: 'Every generated sound is brought to one loudness, −14 LUFS unless you choose another, with its true peak held at −1.5 dBTP.',
    },
    {
      title: 'Refused, not ignored',
      text: 'Ask an effects model for a tempo and you are told which value it cannot use. No setting is dropped in silence.',
    },
  ],
};

export const programs = {
  heading: 'Your programs can ask too',
  text: 'The page and other apps use the same small HTTP API: send a job, follow it, fetch the file. A chat tool that should not use your card on its own prepares a draft, and you press Generate.',
  links: [
    {label: 'Jobs and drafts', to: '/docs/using/jobs'},
    {label: 'API reference', to: '/docs/reference/api'},
  ],
  code: `curl http://127.0.0.1:5774/v1/jobs \\
  -H "Authorization: Bearer $TOKEN" \\
  -H "Content-Type: application/json" \\
  -d '{"operation": "sound_effect",
       "params": {"prompt": "rain on a tin roof",
                  "seconds": 8},
       "wait_s": 60}'`,
};

export const start = {
  heading: 'Run it at home',
  needs: [
    {name: 'Server', text: 'Linux with Docker and its Compose plugin'},
    {name: 'Card', text: 'NVIDIA, with 16 GB free for music and 18 GB for effects'},
    {name: 'Disk', text: 'About 41 GB for both models and 20 GB for their images'},
    {name: 'Models', text: 'ACE-Step 1.5 XL turbo (MIT) and MOSS-SoundEffect v2.0 (Apache-2.0)'},
  ],
  code: `git clone https://github.com/davidamacey/OpenSoundRoom.git
cd OpenSoundRoom
./setup-opensoundroom.sh --published
./opensoundroom.sh start`,
  after: 'Then open http://127.0.0.1:5773 and choose a model. Without a card the page and the library search still work.',
};
