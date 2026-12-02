import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  forceCollide,
  forceLink,
  forceManyBody,
  forceRadial,
  forceSimulation,
  type SimulationLinkDatum,
  type SimulationNodeDatum,
} from 'd3-force';
import { LocateFixed, Maximize2, ZoomIn, ZoomOut } from 'lucide-react';
import type { CategoryMeta, EntityNode, RelationshipEdge, ShortestPathResult } from '../types';

interface SimNode extends SimulationNodeDatum {
  id: string;
  data: EntityNode;
  fx?: number | null;
  fy?: number | null;
}

interface SimLink extends SimulationLinkDatum<SimNode> {
  id: string;
  data: RelationshipEdge;
}

interface Props {
  nodes: EntityNode[];
  edges: RelationshipEdge[];
  categories: Record<string, CategoryMeta>;
  selectedNodeId: string | null;
  selectedEdgeId: string | null;
  searchQuery: string;
  highlightedPath: ShortestPathResult | null;
  onSelectNode: (node: EntityNode) => void;
  onSelectEdge: (edge: RelationshipEdge | null) => void;
  onExpandNode: (nodeId: string) => void;
}

const NODE_TYPE_COLORS: Record<string, string> = {
  person: '#38bdf8',
  company: '#f59e0b',
  board: '#a855f7',
  institution: '#6366f1',
  investor: '#fb923c',
};

export const RelationshipGraph: React.FC<Props> = ({
  nodes,
  edges,
  categories,
  selectedNodeId,
  selectedEdgeId,
  searchQuery,
  highlightedPath,
  onSelectNode,
  onSelectEdge,
  onExpandNode,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const [simPositions, setSimPositions] = useState<Record<string, { x: number; y: number }>>({});
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);
  const [hoveredEdgeId, setHoveredEdgeId] = useState<string | null>(null);

  // Pan & Zoom state
  const [transform, setTransform] = useState({ x: 0, y: 0, scale: 0.88 });
  const isPanningRef = useRef(false);
  const panStartRef = useRef({ x: 0, y: 0, tx: 0, ty: 0 });
  const dragNodeRef = useRef<{ id: string; startX: number; startY: number; moved: boolean } | null>(null);
  const simRef = useRef<ReturnType<typeof forceSimulation<SimNode>> | null>(null);

  // Center viewport initially
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    setTransform({ x: rect.width / 2, y: rect.height / 2, scale: 0.85 });
  }, []);

  const fitToScreen = () => {
    const el = containerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const coords = Object.values(simPositions);
    if (!coords.length) {
      setTransform({ x: rect.width / 2, y: rect.height / 2, scale: 0.85 });
      return;
    }
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const c of coords) {
      if (c.x < minX) minX = c.x;
      if (c.x > maxX) maxX = c.x;
      if (c.y < minY) minY = c.y;
      if (c.y > maxY) maxY = c.y;
    }
    const width = Math.max(200, maxX - minX + 220);
    const height = Math.max(200, maxY - minY + 220);
    const scale = Math.min(1.25, Math.max(0.32, Math.min(rect.width / width, rect.height / height)));
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    setTransform({
      x: rect.width / 2 - cx * scale,
      y: rect.height / 2 - cy * scale,
      scale,
    });
  };

  // Run force layout whenever node/edge topology changes
  useEffect(() => {
    const prevPos = simPositions;
    const simNodes: SimNode[] = nodes.map((n, idx) => {
      const existing = prevPos[n.id];
      const angle = (idx / Math.max(1, nodes.length)) * Math.PI * 2;
      const radius = n.is_target ? 0 : n.depth === 1 ? 230 : n.depth === 2 ? 430 : 610;
      return {
        id: n.id,
        data: n,
        x: existing ? existing.x : Math.cos(angle) * radius,
        y: existing ? existing.y : Math.sin(angle) * radius,
        fx: n.is_target ? 0 : undefined,
        fy: n.is_target ? 0 : undefined,
      };
    });

    const nodeMap = new Map(simNodes.map((n) => [n.id, n]));
    const simLinks: SimLink[] = edges
      .filter((e) => nodeMap.has(e.source_id) && nodeMap.has(e.target_id))
      .map((e) => ({
        id: e.id,
        source: e.source_id,
        target: e.target_id,
        data: e,
      }));

    const sim = forceSimulation<SimNode>(simNodes)
      .force(
        'link',
        forceLink<SimNode, SimLink>(simLinks)
          .id((d) => d.id)
          .distance((l) => (l.data.category === 'current_company' ? 180 : 230))
          .strength(0.35)
      )
      .force('charge', forceManyBody().strength(-520))
      .force(
        'radial',
        forceRadial<SimNode>(
          (d) => (d.data.is_target ? 0 : d.data.depth === 1 ? 230 : d.data.depth === 2 ? 430 : 620),
          0,
          0
        ).strength((d) => (d.data.is_target ? 1.0 : 0.55))
      )
      .force('collide', forceCollide<SimNode>((d) => (d.data.is_target ? 68 : 50)))
      .alphaDecay(0.035);

    simRef.current = sim;

    const updatePositions = () => {
      const next: Record<string, { x: number; y: number }> = {};
      for (const n of simNodes) {
        next[n.id] = { x: n.x ?? 0, y: n.y ?? 0 };
      }
      setSimPositions(next);
    };

    sim.on('tick', updatePositions);
    // Run initial warm ticks so first paint is already clean
    for (let i = 0; i < 60; i++) sim.tick();
    updatePositions();

    return () => {
      sim.stop();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes, edges]);

  const pathNodeSet = useMemo(
    () => new Set(highlightedPath?.found ? highlightedPath.node_ids : []),
    [highlightedPath]
  );
  const pathEdgeSet = useMemo(
    () => new Set(highlightedPath?.found ? highlightedPath.edge_ids : []),
    [highlightedPath]
  );

  const searchLower = searchQuery.trim().toLowerCase();
  const matchingNodeIds = useMemo(() => {
    if (!searchLower) return new Set<string>();
    return new Set(
      nodes
        .filter(
          (n) =>
            n.name.toLowerCase().includes(searchLower) ||
            n.current_title.toLowerCase().includes(searchLower) ||
            n.current_company.toLowerCase().includes(searchLower)
        )
        .map((n) => n.id)
    );
  }, [nodes, searchLower]);

  const activeFocusId = hoveredNodeId || selectedNodeId;
  const connectedToFocus = useMemo(() => {
    if (!activeFocusId) return new Set<string>();
    const s = new Set<string>([activeFocusId]);
    for (const e of edges) {
      if (e.source_id === activeFocusId) s.add(e.target_id);
      if (e.target_id === activeFocusId) s.add(e.source_id);
    }
    return s;
  }, [activeFocusId, edges]);

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    const el = containerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const factor = e.deltaY < 0 ? 1.12 : 0.89;
    setTransform((prev) => {
      const nextScale = Math.min(2.4, Math.max(0.24, prev.scale * factor));
      const ratio = nextScale / prev.scale;
      return {
        scale: nextScale,
        x: mx - (mx - prev.x) * ratio,
        y: my - (my - prev.y) * ratio,
      };
    });
  };

  const handlePointerDownCanvas = (e: React.PointerEvent) => {
    if (e.button !== 0 && e.pointerType === 'mouse') return;
    isPanningRef.current = true;
    panStartRef.current = { x: e.clientX, y: e.clientY, tx: transform.x, ty: transform.y };
  };

  const handlePointerMove = (e: React.PointerEvent) => {
    if (dragNodeRef.current) {
      const dx = (e.clientX - dragNodeRef.current.startX) / transform.scale;
      const dy = (e.clientY - dragNodeRef.current.startY) / transform.scale;
      if (Math.abs(dx) > 4 || Math.abs(dy) > 4) dragNodeRef.current.moved = true;
      const id = dragNodeRef.current.id;
      const sim = simRef.current;
      if (sim) {
        const node = sim.nodes().find((n) => n.id === id);
        if (node) {
          node.fx = (node.fx ?? node.x ?? 0) + dx;
          node.fy = (node.fy ?? node.y ?? 0) + dy;
          dragNodeRef.current.startX = e.clientX;
          dragNodeRef.current.startY = e.clientY;
          sim.alpha(0.15).restart();
        }
      }
      return;
    }
    if (isPanningRef.current) {
      const dx = e.clientX - panStartRef.current.x;
      const dy = e.clientY - panStartRef.current.y;
      setTransform((prev) => ({
        ...prev,
        x: panStartRef.current.tx + dx,
        y: panStartRef.current.ty + dy,
      }));
    }
  };

  const handlePointerUp = () => {
    isPanningRef.current = false;
    if (dragNodeRef.current) {
      const { id, moved } = dragNodeRef.current;
      dragNodeRef.current = null;
      if (!moved) {
        const node = nodes.find((n) => n.id === id);
        if (node) onSelectNode(node);
      }
    }
  };

  return (
    <div
      ref={containerRef}
      className="graph-canvas-wrapper"
      style={{ touchAction: 'none' }}
      onWheel={handleWheel}
      onPointerDown={handlePointerDownCanvas}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerCancel={handlePointerUp}
    >
      {/* Top-right Zoom & Fit Controls */}
      <div className="graph-controls" onPointerDown={(e) => e.stopPropagation()}>
        <button
          title="Zoom In"
          onClick={() => setTransform((p) => ({ ...p, scale: Math.min(2.4, p.scale * 1.18) }))}
        >
          <ZoomIn size={15} />
        </button>
        <button
          title="Zoom Out"
          onClick={() => setTransform((p) => ({ ...p, scale: Math.max(0.24, p.scale * 0.85) }))}
        >
          <ZoomOut size={15} />
        </button>
        <button title="Fit Graph to Screen" onClick={fitToScreen}>
          <Maximize2 size={15} />
        </button>
        <button
          title="Center on Target Executive"
          onClick={() => {
            const el = containerRef.current;
            if (!el) return;
            const rect = el.getBoundingClientRect();
            setTransform({ x: rect.width / 2, y: rect.height / 2, scale: 0.9 });
          }}
        >
          <LocateFixed size={15} />
        </button>
      </div>

      {/* Bottom-left Legend */}
      <div className="graph-legend" onPointerDown={(e) => e.stopPropagation()}>
        <div className="legend-row">
          <span className="legend-line solid" /> Confirmed / High Confidence
          <span className="legend-line dashed" /> Possible / Inferred
        </div>
        <div className="legend-row">
          <span className="legend-dot" style={{ background: '#38bdf8' }} /> Person
          <span className="legend-dot" style={{ background: '#f59e0b' }} /> Company
          <span className="legend-dot" style={{ background: '#a855f7' }} /> Board
          <span className="legend-dot" style={{ background: '#6366f1' }} /> Institution
          <span className="legend-dot" style={{ background: '#fb923c' }} /> Investor
        </div>
      </div>

      <svg className="graph-svg" width="100%" height="100%">
        <defs>
          <radialGradient id="targetGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#10b981" stopOpacity="0.45" />
            <stop offset="100%" stopColor="#10b981" stopOpacity="0" />
          </radialGradient>
          <filter id="pathGlow" x="-30%" y="-30%" width="160%" height="160%">
            <feGaussianBlur stdDeviation="3.5" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        <g transform={`translate(${transform.x}, ${transform.y}) scale(${transform.scale})`}>
          {/* Depth Concentric Guides */}
          {[230, 430, 620].map((r, i) => (
            <circle
              key={r}
              cx={0}
              cy={0}
              r={r}
              fill="none"
              stroke="rgba(148, 163, 184, 0.08)"
              strokeDasharray="4 6"
              strokeWidth={1}
            >
              <title>{`Depth Level ${i + 1}`}</title>
            </circle>
          ))}

          {/* Edges */}
          {edges.map((edge) => {
            const s = simPositions[edge.source_id];
            const t = simPositions[edge.target_id];
            if (!s || !t) return null;
            const catColor = categories[edge.category]?.color || '#64748b';
            const isPath = pathEdgeSet.has(edge.id);
            const isSelected = selectedEdgeId === edge.id;
            const isHovered = hoveredEdgeId === edge.id;
            const isFocusLinked =
              !activeFocusId || edge.source_id === activeFocusId || edge.target_id === activeFocusId;
            const dimmed =
              (highlightedPath?.found && !isPath) ||
              (!highlightedPath?.found && activeFocusId && !isFocusLinked);

            const mx = (s.x + t.x) / 2;
            const my = (s.y + t.y) / 2;

            return (
              <g
                key={edge.id}
                style={{ cursor: 'pointer', opacity: dimmed ? 0.16 : edge.is_confirmed ? 0.88 : 0.62 }}
                onClick={(ev) => {
                  ev.stopPropagation();
                  onSelectEdge(edge);
                }}
                onMouseEnter={() => setHoveredEdgeId(edge.id)}
                onMouseLeave={() => setHoveredEdgeId(null)}
              >
                {/* Invisible wider hit-area */}
                <line x1={s.x} y1={s.y} x2={t.x} y2={t.y} stroke="transparent" strokeWidth={14} />
                <line
                  x1={s.x}
                  y1={s.y}
                  x2={t.x}
                  y2={t.y}
                  stroke={isPath ? '#facc15' : catColor}
                  strokeWidth={isPath || isSelected || isHovered ? 3.2 : edge.is_confirmed ? 1.8 : 1.4}
                  strokeDasharray={edge.is_confirmed ? undefined : '6 4'}
                  filter={isPath ? 'url(#pathGlow)' : undefined}
                />
                {(isHovered || isSelected || isPath) && (
                  <g transform={`translate(${mx}, ${my})`}>
                    <rect
                      x={-72}
                      y={-12}
                      width={144}
                      height={22}
                      rx={6}
                      fill="#0f172a"
                      stroke={isPath ? '#facc15' : catColor}
                      strokeWidth={1}
                    />
                    <text
                      textAnchor="middle"
                      y={3}
                      fill="#f8fafc"
                      fontSize={10}
                      fontWeight={500}
                    >
                      {edge.description.slice(0, 24)}
                      {edge.description.length > 24 ? '…' : ''}
                    </text>
                  </g>
                )}
              </g>
            );
          })}

          {/* Nodes */}
          {nodes.map((node) => {
            const pos = simPositions[node.id];
            if (!pos) return null;
            const color = node.is_target ? '#10b981' : NODE_TYPE_COLORS[node.node_type] || '#38bdf8';
            const radius = node.is_target ? 30 : node.node_type === 'person' ? 20 : 17;
            const isSelected = selectedNodeId === node.id;
            const isPath = pathNodeSet.has(node.id);
            const isMatch = matchingNodeIds.has(node.id);
            const dimmed =
              (highlightedPath?.found && !isPath) ||
              (searchLower && !isMatch && !node.is_target) ||
              (!highlightedPath?.found && !searchLower && activeFocusId && !connectedToFocus.has(node.id));

            const initials = node.name
              .split(/\s+/)
              .slice(0, 2)
              .map((w) => w[0]?.toUpperCase() || '')
              .join('');

            return (
              <g
                key={node.id}
                transform={`translate(${pos.x}, ${pos.y})`}
                style={{ cursor: 'pointer', opacity: dimmed ? 0.2 : 1 }}
                onMouseEnter={() => setHoveredNodeId(node.id)}
                onMouseLeave={() => setHoveredNodeId(null)}
                onPointerDown={(ev) => {
                  ev.stopPropagation();
                  dragNodeRef.current = { id: node.id, startX: ev.clientX, startY: ev.clientY, moved: false };
                }}
                onDoubleClick={(ev) => {
                  ev.stopPropagation();
                  if (node.node_type === 'person') onExpandNode(node.id);
                }}
              >
                {node.is_target && <circle r={54} fill="url(#targetGlow)" />}
                {(isSelected || isPath || isMatch) && (
                  <circle
                    r={radius + 6}
                    fill="none"
                    stroke={isPath ? '#facc15' : isMatch ? '#f43f5e' : '#ffffff'}
                    strokeWidth={2.2}
                    strokeDasharray={isPath ? undefined : '4 3'}
                  />
                )}

                {node.node_type === 'company' || node.node_type === 'investor' ? (
                  <rect
                    x={-radius}
                    y={-radius}
                    width={radius * 2}
                    height={radius * 2}
                    rx={6}
                    fill="#0f172a"
                    stroke={color}
                    strokeWidth={2.4}
                  />
                ) : node.node_type === 'board' ? (
                  <polygon
                    points={`0,${-radius - 3} ${radius + 3},0 0,${radius + 3} ${-radius - 3},0`}
                    fill="#0f172a"
                    stroke={color}
                    strokeWidth={2.4}
                  />
                ) : (
                  <circle
                    r={radius}
                    fill={node.is_target ? '#064e3b' : '#0f172a'}
                    stroke={color}
                    strokeWidth={node.is_target ? 3.2 : 2.2}
                  />
                )}

                <text
                  textAnchor="middle"
                  dy="0.35em"
                  fill="#f8fafc"
                  fontSize={node.is_target ? 13 : 10}
                  fontWeight={700}
                >
                  {initials}
                </text>

                {/* Expandable indicator dot for unexpanded person nodes */}
                {node.node_type === 'person' && !node.expanded && (
                  <g transform={`translate(${radius - 2}, ${-radius + 2})`}>
                    <circle r={6} fill="#0284c7" stroke="#0f172a" strokeWidth={1.5} />
                    <text textAnchor="middle" dy="0.33em" fill="#fff" fontSize={9} fontWeight={700}>
                      +
                    </text>
                  </g>
                )}

                {/* Label pill */}
                <g transform={`translate(0, ${radius + 14})`}>
                  <text
                    textAnchor="middle"
                    fill="#f1f5f9"
                    fontSize={node.is_target ? 12.5 : 10.5}
                    fontWeight={node.is_target ? 700 : 600}
                    stroke="#090d16"
                    strokeWidth={3.5}
                    paintOrder="stroke"
                  >
                    {node.name}
                  </text>
                  {node.current_title && (
                    <text
                      y={12}
                      textAnchor="middle"
                      fill="#94a3b8"
                      fontSize={8.8}
                      stroke="#090d16"
                      strokeWidth={2.5}
                      paintOrder="stroke"
                    >
                      {node.current_title.slice(0, 32)}
                      {node.current_title.length > 32 ? '…' : ''}
                    </text>
                  )}
                </g>
              </g>
            );
          })}
        </g>
      </svg>
    </div>
  );
};
