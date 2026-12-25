import { Background, Controls, Edge, Node, ReactFlow } from '@xyflow/react';
import '@xyflow/react/dist/style.css';

const PIPELINE_NODES: Node[] = [
  {
    id: 'intake',
    position: { x: 20, y: 80 },
    data: { label: 'Telegram / Web Intake' },
    style: {
      borderRadius: 8,
      border: '1px solid #cbd5e1',
      background: '#f8fafc',
      color: '#0f172a',
      fontSize: 12,
      fontWeight: 600,
      padding: '8px 12px',
    },
  },
  {
    id: 'intent',
    position: { x: 210, y: 80 },
    data: { label: 'IntentAgent (Gemini)' },
    style: {
      borderRadius: 8,
      border: '1px solid #99f6e4',
      background: '#f0fdfa',
      color: '#115e59',
      fontSize: 12,
      fontWeight: 600,
      padding: '8px 12px',
    },
  },
  {
    id: 'plan',
    position: { x: 400, y: 80 },
    data: { label: 'PlanningAgent + SSRF Gate' },
    style: {
      borderRadius: 8,
      border: '1px solid #cbd5e1',
      background: '#f8fafc',
      color: '#0f172a',
      fontSize: 12,
      fontWeight: 600,
      padding: '8px 12px',
    },
  },
  {
    id: 'discover',
    position: { x: 610, y: 20 },
    data: { label: 'SourceDiscoveryAgent' },
    style: {
      borderRadius: 8,
      border: '1px solid #cbd5e1',
      background: '#ffffff',
      color: '#0f172a',
      fontSize: 12,
      fontWeight: 500,
      padding: '8px 12px',
    },
  },
  {
    id: 'scrape',
    position: { x: 610, y: 140 },
    data: { label: 'Scraping & Dedup Worker' },
    style: {
      borderRadius: 8,
      border: '1px solid #cbd5e1',
      background: '#ffffff',
      color: '#0f172a',
      fontSize: 12,
      fontWeight: 500,
      padding: '8px 12px',
    },
  },
  {
    id: 'analysis',
    position: { x: 830, y: 80 },
    data: { label: 'Analysis & Reporting' },
    style: {
      borderRadius: 8,
      border: '1px solid #99f6e4',
      background: '#f0fdfa',
      color: '#115e59',
      fontSize: 12,
      fontWeight: 600,
      padding: '8px 12px',
    },
  },
];

const PIPELINE_EDGES: Edge[] = [
  { id: 'e1', source: 'intake', target: 'intent', animated: true },
  { id: 'e2', source: 'intent', target: 'plan' },
  { id: 'e3', source: 'plan', target: 'discover' },
  { id: 'e4', source: 'discover', target: 'scrape' },
  { id: 'e5', source: 'scrape', target: 'analysis', animated: true },
];

export function AgentPipelineFlow() {
  return (
    <div className="h-64 w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 overflow-hidden">
      <ReactFlow
        nodes={PIPELINE_NODES}
        edges={PIPELINE_EDGES}
        fitView
        nodesDraggable={false}
        nodesConnectable={false}
        proOptions={{ hideAttribution: true }}
      >
        <Background gap={16} size={1} color="#cbd5e1" />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
