import { FormEvent, useRef, useState } from "react";

import { api, User } from "../api/client";

interface CloudShellDrawerProps {
  open: boolean;
  user: User;
  selectedRegion: string;
  onClose: () => void;
}

interface ShellEntry {
  id: string;
  cmd?: string;
  output: string;
}

const HELP_TEXT = `Mini Cloud CloudShell (AWS CLI v2 Interactive Shell)
Supported live commands against your account API:
  aws sts get-caller-identity
  aws configure list
  aws ec2 describe-instances
  aws s3 ls
  aws rds describe-db-instances
  aws dynamodb list-tables
  aws sqs list-queues
  aws sns list-topics
  aws lambda list-functions
  aws iam list-access-keys
  aws cloudtrail lookup-events
  clear`;

export function CloudShellDrawer({ open, user, selectedRegion, onClose }: CloudShellDrawerProps) {
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [entries, setEntries] = useState<ShellEntry[]>([
    {
      id: "welcome",
      output: `Connected to Mini Cloud CloudShell (${selectedRegion || "us-east-1"}) as ${user.email}. Type 'help' to list live commands.`,
    },
  ]);
  const bodyRef = useRef<HTMLDivElement | null>(null);

  if (!open) return null;

  const append = (cmd: string, output: string) => {
    setEntries((prev) => [...prev, { id: `${Date.now()}-${Math.random()}`, cmd, output }]);
    window.setTimeout(() => {
      if (bodyRef.current) {
        bodyRef.current.scrollTop = bodyRef.current.scrollHeight;
      }
    }, 30);
  };

  async function runCommand(raw: string) {
    const cmd = raw.trim();
    if (!cmd) return;
    const norm = cmd.toLowerCase().replace(/\s+/g, " ");

    if (norm === "clear") {
      setEntries([]);
      return;
    }
    if (norm === "help" || norm === "aws help") {
      append(cmd, HELP_TEXT);
      return;
    }

    setBusy(true);
    try {
      let result: unknown;
      if (norm === "aws sts get-caller-identity") {
        result = {
          UserId: user.id,
          Account: user.id.replace(/-/g, "").slice(0, 12),
          Arn: `arn:aws:iam::${user.id.replace(/-/g, "").slice(0, 12)}:user/${user.email}`,
        };
      } else if (norm === "aws configure list") {
        result = {
          profile: "cloudshell-default",
          region: selectedRegion || "us-east-1",
          output: "json",
        };
      } else if (norm === "aws ec2 describe-instances") {
        result = await api.listInstances();
      } else if (norm === "aws s3 ls") {
        result = await api.listObjects();
      } else if (norm === "aws rds describe-db-instances") {
        result = await api.listRdsDatabases();
      } else if (norm === "aws dynamodb list-tables") {
        result = await api.listDynamoTables();
      } else if (norm === "aws sqs list-queues") {
        result = await api.listSqsQueues();
      } else if (norm === "aws sns list-topics") {
        result = await api.listSnsTopics();
      } else if (norm === "aws lambda list-functions") {
        result = await api.listLambdaFunctions();
      } else if (norm === "aws iam list-access-keys") {
        result = await api.listIamKeys();
      } else if (norm === "aws cloudtrail lookup-events") {
        result = await api.listCloudTrailEvents({ limit: 15 });
      } else {
        append(cmd, `Unknown command: '${cmd}'. Type 'help' for supported AWS CLI commands.`);
        return;
      }
      append(cmd, JSON.stringify(result, null, 2));
    } catch (err) {
      append(cmd, `Error: ${err instanceof Error ? err.message : "Command failed"}`);
    } finally {
      setBusy(false);
    }
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const val = input;
    setInput("");
    void runCommand(val);
  };

  return (
    <section className="aws-cloudshell-drawer" aria-label="AWS CloudShell Terminal">
      <div className="aws-cloudshell-header">
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <strong style={{ color: "#ff9900" }}>&gt;_ AWS CloudShell</strong>
          <span style={{ color: "#8d99ae" }}>Region: {selectedRegion || "us-east-1"}</span>
        </div>
        <div style={{ display: "flex", gap: "0.5rem" }}>
          <button
            type="button"
            className="aws-bottom-btn"
            onClick={() => void runCommand("aws sts get-caller-identity")}
          >
            Whoami
          </button>
          <button
            type="button"
            className="aws-bottom-btn"
            onClick={() => void runCommand("aws ec2 describe-instances")}
          >
            EC2 List
          </button>
          <button type="button" className="aws-bottom-btn" onClick={() => setEntries([])}>
            Clear
          </button>
          <button type="button" className="aws-bottom-btn" onClick={onClose}>
            Minimize
          </button>
        </div>
      </div>

      <div ref={bodyRef} className="aws-cloudshell-body">
        {entries.map((entry) => (
          <div key={entry.id} style={{ marginBottom: "0.65rem" }}>
            {entry.cmd && (
              <div style={{ color: "#66d9ef" }}>
                [cloudshell-user@minicloud ~]$ {entry.cmd}
              </div>
            )}
            <pre style={{ margin: 0, whiteSpace: "pre-wrap", wordBreak: "break-word" }}>
              {entry.output}
            </pre>
          </div>
        ))}
      </div>

      <form className="aws-cloudshell-input-row" onSubmit={handleSubmit}>
        <span style={{ color: "#50fa7b" }}>[cloudshell ~]$</span>
        <input
          type="text"
          className="aws-cloudshell-input"
          value={input}
          disabled={busy}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Type 'aws sts get-caller-identity' or 'help'..."
          autoFocus
        />
      </form>
    </section>
  );
}
