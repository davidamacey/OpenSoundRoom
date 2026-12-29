import { defineEnvVars } from '@sveltejs/kit/env';

// Read when the server runs. Unset is allowed: each reader has its own default.
const optional = (value: string | undefined) => value;

export const variables = defineEnvVars({
  OPENSOUNDROOM_API_URL: { schema: optional, description: 'Where the API answers.' },
  OPENSOUNDROOM_API_TOKEN_FILE: {
    schema: optional,
    description: "The file with the API's access token."
  },
  OPENSOUNDROOM_API_TOKEN: {
    schema: optional,
    description: 'The token itself, for development with the fake API.'
  },
  OPENSOUNDROOM_PAGE_TOKEN_FILE: {
    schema: optional,
    description: "The file with the page's own key, which approving a draft needs."
  },
  OPENSOUNDROOM_PAGE_TOKEN: {
    schema: optional,
    description: 'The key itself, for development with the fake API.'
  }
});
