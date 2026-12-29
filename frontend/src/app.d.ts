declare global {
  namespace App {
    interface Locals {
      /** A passphrase is set (hooks.server.ts). */
      signInRequired?: boolean;
    }
  }
  /** The web app's version, from package.json (vite.config.ts). */
  const __APP_VERSION__: string;
}

export {};
