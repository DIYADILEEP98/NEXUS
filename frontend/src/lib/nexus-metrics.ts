export interface Agent {
  id: string;
  name: string;
  status: string;
  agent_type: string;
  department: string | null;
  model_name: string | null;
  requires_approval: boolean;
}

export interface Task {
  id: string;
  title: string;
  status: string;
  agent_id: string | null;
  priority: string;
  created_at: string;
  completed_at: string | null;
}

export function calculateMetrics(
  agents: Agent[],
  tasks: Task[],
  days: number,
  now: number
) {
  const dayMs = 86400000;

  const start =
    Math.floor(now / dayMs) * dayMs - (days - 1) * dayMs;

  const filtered = tasks.filter((task) => {
    const timestamp = Date.parse(task.created_at);

    return (
      Number.isFinite(timestamp) &&
      timestamp >= start &&
      timestamp <= now
    );
  });

  const activeAgents = agents.filter(
    (agent) => agent.status === "active"
  ).length;

  const completed = filtered.filter(
    (task) => task.status === "completed"
  ).length;

  const failed = filtered.filter(
    (task) => task.status === "failed"
  ).length;

  const pendingApprovals = tasks.filter(
    (task) => task.status === "awaiting_approval"
  ).length;

  const running = filtered.filter(
    (task) => task.status === "running"
  ).length;

  const successRate =
    completed + failed > 0
      ? ((completed / (completed + failed)) * 100).toFixed(1) + "%"
      : "N/A";

  const activity = Array.from({ length: days }, (_, index) => {
    const date = new Date(start + index * dayMs);

    const key = date.toISOString().slice(0, 10);

    const dailyTasks = filtered.filter(
      (task) =>
        new Date(task.created_at).toISOString().slice(0, 10) === key
    );

    return {
      date: date.toLocaleDateString("en-GB", {
        day: "numeric",
        month: "short",
        timeZone: "UTC",
      }),
      created: dailyTasks.length,
      completed: dailyTasks.filter(
        (task) => task.status === "completed"
      ).length,
      failed: dailyTasks.filter(
        (task) => task.status === "failed"
      ).length,
    };
  });

  const statusDistribution = [
    { name: "Completed", value: completed, color: "#10b981" },
    { name: "Failed", value: failed, color: "#f43f5e" },
    { name: "Running", value: running, color: "#06b6d4" },
    {
      name: "Awaiting approval",
      value: filtered.filter(
        (task) => task.status === "awaiting_approval"
      ).length,
      color: "#f59e0b",
    },
    {
      name: "Queued",
      value: filtered.filter(
        (task) => task.status === "queued"
      ).length,
      color: "#8b5cf6",
    },
    {
      name: "Pending",
      value: filtered.filter(
        (task) => task.status === "pending"
      ).length,
      color: "#64748b",
    },
    {
      name: "Cancelled",
      value: filtered.filter(
        (task) => task.status === "cancelled"
      ).length,
      color: "#475569",
    },
  ];

  return {
    activeAgents,
    totalAgents: agents.length,
    totalTasks: filtered.length,
    completed,
    failed,
    pendingApprovals,
    running,
    successRate,
    activity,
    statusDistribution,
    recentTasks: [...filtered]
      .sort(
        (a, b) =>
          Date.parse(b.created_at) - Date.parse(a.created_at)
      )
      .slice(0, 8),
  };
}
