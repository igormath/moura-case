import { rejectOrigin, sessionRedirect, setSession, validOrigin } from "../../../server/session";

export function POST(request: Request) {
  if (!validOrigin(request)) return rejectOrigin();
  const response = sessionRedirect();
  setSession(response, "", 0);
  return response;
}
