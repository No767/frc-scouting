# Troubleshooting

## When something breaks

| Symptom                                                                                                   | Fix                                                                                                                 |
| --------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| `mise: command not found`, or PowerShell says `The term 'mise' is not recognized`                         | Install mise. See [Installing mise](https://mise.jdx.dev/installing-mise.html).                                     |
| PowerShell says `running scripts is disabled on this system` when it opens                                | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then open a new terminal.                                |
| mise says `are not trusted`                                                                               | In the repo's root folder, run `mise trust`.                                                                        |
| `pnpm: command not found`, or PowerShell says `The term 'pnpm' is not recognized`                         | Do steps 2 and 3 of [Setup](setup.md#setup) again.                                                                  |
| `ERR_PNPM_MINIMUM_RELEASE_AGE_VIOLATION`                                                                  | A dependency version is less than a day old. Wait a day, then run `mise run web:install` again.                     |
| The team number doesn't fill in, and the browser's **Network** tab shows `401` from `thebluealliance.com` | Check `VITE_TBA_API_KEY` in `web/.env.local`. Stop the dev server with `Ctrl+C`, then run `mise run web:dev` again. |
| The **Deploy UI** workflow fails at **Build website**                                                     | Run `mise run web:build`. Fix the errors it prints, then push again.                                                |
