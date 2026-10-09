// Shared sessionStorage key + helper so any page (notification bell, dashboard
// insights, ...) can hand a pre-filled question off to the AI chat page — e.g. a
// "Hỏi Finmate AI" action on a budget-overrun notification. Deliberately does NOT
// auto-send: the user still reviews/edits the drafted question and hits send
// themselves on the chat page, same human-confirms-first pattern as every other AI
// action in this app. The ai-chat page already reads this same key to restore an
// unsent draft across navigation, so writing to it here is enough — no new API.
export const CHAT_DRAFT_STORAGE_KEY = 'finmate:chatDraft';

export function askFinmateAi(router: { push: (href: string) => void }, question: string) {
  try {
    sessionStorage.setItem(CHAT_DRAFT_STORAGE_KEY, question);
  } catch {
    // sessionStorage unavailable (e.g. some private-browsing modes) — still navigate,
    // just without the prefilled draft.
  }
  router.push('/user/ai-chat');
}
