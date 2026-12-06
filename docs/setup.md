# Initialization of development environment

## Prerequisites

- [Git](https://git-scm.com/downloads)
- [mise](https://mise.jdx.dev/installing-mise.html)
- A read API key from The Blue Alliance. See [Create a Blue Alliance API key](#create-a-blue-alliance-api-key).

## Create a Blue Alliance API key

1. Log in at https://www.thebluealliance.com/account.
2. Go to **Read API Keys**.
3. Enter a description, then click **Add New Key**.
4. Copy the key under **X-TBA-AUTH-KEY**.

## Setup

On Windows, run every command in PowerShell.

1. Clone the repo:

   ```sh
   git clone https://github.com/No767/frc-scouting.git
   cd frc-scouting
   ```

   > [!NOTE]
   > After the first clone, trust the project's `mise.toml`:
   >
   > ```sh
   > mise trust
   > ```

2. Activate mise in the current terminal.

   macOS and Linux:

   ```sh
   eval "$(mise activate)"
   ```

   Windows:

   ```powershell
   (&mise activate pwsh) | Out-String | Invoke-Expression
   ```

   > [!NOTE]
   > For convenience, instead of activating mise on every new terminal, see <https://mise.jdx.dev/shell-setup.html> for further instructions

3. Install project toolchains:

   ```sh
   mise install
   ```

4. Install the project dependencies:

   ```sh
   mise run web:install
   ```

5. Create `web/.env.local` from the template.

   macOS and Linux:

   ```sh
   cp web/.env.example web/.env.local
   ```

   Windows:

   ```powershell
   Copy-Item web/.env.example web/.env.local
   ```

6. In `web/.env.local`, set `VITE_TBA_API_KEY` to your [Blue Alliance key](#create-a-blue-alliance-api-key):

   ```sh
   VITE_TBA_API_KEY=<your key>
   ```

7. Start the dev server:

   ```sh
   mise run web:dev
   ```

8. Open the `Local` URL that the dev server prints. The default is http://localhost:8000/.
