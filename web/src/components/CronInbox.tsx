import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import type { CronInboxPage } from "@hermes/shared";
import { Button } from "@nous-research/ui/ui/components/button";
import { useProfileScope } from "@/contexts/useProfileScope";
import { useI18n } from "@/i18n";
import { en } from "@/i18n/en";
import { api } from "@/lib/api";
import { isDashboardEmbeddedChatEnabled } from "@/lib/dashboard-flags";

function InboxPage({ profile, cliProfile }: { profile: string; cliProfile: string }) {
  const { t } = useI18n();
  const copy = t.cron.inbox ?? en.cron.inbox!;
  const navigate = useNavigate();
  const [page, setPage] = useState<CronInboxPage>();
  const [offset, setOffset] = useState(0);
  const [revision, refresh] = useState(0);
  const [error, setError] = useState("");
  const [resume, setResume] = useState("");
  const alive = useRef(false);
  const lastOpen = useRef(0);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  useEffect(() => {
    let current = true;
    setError("");
    setPage(undefined);
    void api.getCronInbox(profile, offset).then(
      (result) => {
        if (current) setPage(result);
      },
      (err) => {
        if (current) setError(String(err));
      },
    );
    return () => {
      current = false;
    };
  }, [offset, profile, revision]);

  async function open(id: string) {
    const request = ++lastOpen.current;
    try {
      const result = await api.openCronInboxItem(profile, id);
      if (!alive.current || request !== lastOpen.current) return;
      if (isDashboardEmbeddedChatEnabled()) {
        navigate(`/chat?resume=${encodeURIComponent(result.session_id)}`);
      } else {
        setResume(`forx${cliProfile ? ` -p ${cliProfile}` : ""} chat --resume ${result.session_id}`);
        refresh((value) => value + 1);
      }
    } catch (err) {
      if (alive.current && request === lastOpen.current) setError(String(err));
    }
  }
  return (
    <section aria-label={copy.title} className="grid gap-2">
      {error && <p role="alert">{error}</p>}
      {!error && !page && <p>{t.common.loading}</p>}
      {page?.items.length === 0 && <p>{copy.empty}</p>}
      {page?.items.map((item) => (
        <button
          type="button"
          key={item.session_id}
          className="rounded border p-3 text-left"
          onClick={() => void open(item.session_id)}
        >
          <span className={item.unread ? "font-semibold" : ""}>
            {item.unread && <span aria-label={copy.unread}>● </span>}
            {item.name}
          </span>
          <time className="ml-2 text-xs" dateTime={new Date(item.delivered_at * 1000).toISOString()}>
            {new Date(item.delivered_at * 1000).toLocaleString()}
          </time>
          <span className="mt-1 block">{item.preview}</span>
        </button>
      ))}
      <div className="flex gap-2">
        <Button size="sm" onClick={() => refresh((value) => value + 1)}>
          {t.common.refresh}
        </Button>
        {offset > 0 && (
          <Button size="sm" onClick={() => setOffset(offset - 20)}>
            {copy.previous}
          </Button>
        )}
        {page?.has_more && (
          <Button size="sm" onClick={() => setOffset(offset + 20)}>
            {copy.next}
          </Button>
        )}
      </div>
      {resume && <code>{resume}</code>}
    </section>
  );
}

export function CronInbox() {
  const { profile, currentProfile } = useProfileScope();
  return (
    <InboxPage
      key={JSON.stringify([profile, currentProfile])}
      profile={profile}
      cliProfile={profile || currentProfile}
    />
  );
}
