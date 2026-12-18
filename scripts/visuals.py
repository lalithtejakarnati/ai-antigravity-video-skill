"""
Modular procedural visual generator for automated video pipelines.
Produces production-grade, full-frame Canvas 2D animations strictly compliant with zero-text rules.

Supports:
- Channels: backpage (The Back Page) and promptlogic (Practical Tech & Career Lab)
- Formats: 9:16 vertical (Shorts: 1080x1920) and 16:9 widescreen (Long: 1920x1080)
- Styles: stick-story, inside-out, deep-dive, paper-atlas, night-file, tall-tale
"""

import json


def get_channel_palette(channel_id):
    """Return color palette for channel."""
    if channel_id == "backpage":
        return {
            "BG": "#1E2024",
            "SURFACE": "#2A2E35",
            "BORDER": "#3E4450",
            "ACCENT": "#E5A93C",       # Antique Amber / Gold
            "CREAM": "#F4EBD9",        # Parchment Cream
            "SECONDARY": "#B83A4B",    # Crimson Wax Red
            "HIGHLIGHT": "#4A90E2",    # Deep Oceanic Blue
            "MUTED": "#8C93A0",
        }
    else:  # promptlogic (Bright, colorful daylight whiteboard & studio palette)
        return {
            "BG": "#EFF6FF",           # Bright Daylight Sky Tint
            "SURFACE": "#FFFFFF",      # Crisp Whiteboard Card Surface
            "BORDER": "#CBD5E1",       # Clean Slate Border
            "ACCENT": "#2563EB",       # Vibrant Cobalt Blue
            "CREAM": "#1E293B",        # Crisp Dark Slate Ink for high contrast
            "SECONDARY": "#10B981",    # Fresh Emerald Green
            "HIGHLIGHT": "#F59E0B",    # Warm Sunny Amber / Orange
            "MUTED": "#64748B",
        }


def build_stick_story_body(cid, is_long, pal):
    """Generate drawing body for stick-story style."""
    BG = pal["BG"]
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]
    MUTED = pal["MUTED"]

    if cid == "promptlogic":
        if is_long:
            # 16:9 Widescreen Tech Workstation for PromptLogic
            return f"""
        // 16:9 Widescreen Tech Workstation (PromptLogic)
        const gy = 820;

        // Ambient radial background glow
        const rad = ctx.createRadialGradient(cx, gy - 240, 60, cx, gy - 240, W * 0.75);
        rad.addColorStop(0, '{ACCENT}1c');
        rad.addColorStop(0.6, '{ACCENT}06');
        rad.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = rad;
        ctx.fillRect(0, 0, W, H);

        // Tech grid floor
        ctx.strokeStyle = '{BORDER}33';
        ctx.lineWidth = 1.5;
        for (let x = 60; x < W; x += 80) {{
          ctx.beginPath(); ctx.moveTo(x, gy); ctx.lineTo(x, H); ctx.stroke();
        }}
        for (let y = gy; y < H; y += 45) {{
          ctx.beginPath(); ctx.moveTo(60, y); ctx.lineTo(W - 60, y); ctx.stroke();
        }}

        // Baseline ground
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(60, gy); ctx.lineTo(W - 60, gy); ctx.stroke();

        // Modern developer workstation desk
        ctx.fillStyle = '{SURFACE}';
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.roundRect(cx - 520, gy - 160, 1040, 24, 6);
        ctx.fill(); ctx.stroke();
        ctx.strokeStyle = '{ACCENT}44';
        ctx.beginPath();
        ctx.moveTo(cx - 510, gy - 158); ctx.lineTo(cx + 510, gy - 158); ctx.stroke();

        // Desk pylons
        ctx.fillStyle = '{SURFACE}';
        ctx.fillRect(cx - 460, gy - 136, 26, 136);
        ctx.fillRect(cx + 434, gy - 136, 26, 136);

        // PC Workstation Tower
        ctx.fillStyle = '#0F141C';
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.roundRect(cx + 360, gy - 36, 95, 172, 8);
        ctx.fill(); ctx.stroke();
        ctx.fillStyle = '{HIGHLIGHT}';
        ctx.fillRect(cx + 372, gy - 20, 4, 140);
        ctx.fillStyle = '{ACCENT}33';
        ctx.beginPath(); ctx.arc(cx + 418, gy + 50, 24, 0, Math.PI * 2); ctx.fill();

        function drawStickman(sx, sy, pose = {{}}, scale = 1.3) {{
          ctx.save();
          ctx.translate(sx, sy);
          ctx.scale(scale, scale);

          const headR = 34;
          const spineTop = -80;
          const hipY = 20;

          // Head glow & circle
          ctx.fillStyle = '{ACCENT}28';
          ctx.beginPath(); ctx.arc(0, spineTop - headR - 10, headR + 14, 0, Math.PI * 2); ctx.fill();
          ctx.strokeStyle = '{CREAM}';
          ctx.fillStyle = '{BG}';
          ctx.lineWidth = 5;
          ctx.beginPath(); ctx.arc(0, spineTop - headR - 10, headR, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

          // Expressive eyes
          const lookX = pose.lookX || 0, lookY = pose.lookY || 0;
          ctx.fillStyle = '{ACCENT}';
          ctx.beginPath();
          ctx.arc(-9 + lookX * 5, spineTop - headR - 12 + lookY * 4, 5, 0, Math.PI * 2);
          ctx.arc(9 + lookX * 5, spineTop - headR - 12 + lookY * 4, 5, 0, Math.PI * 2);
          ctx.fill();

          // Spine
          ctx.strokeStyle = '{CREAM}';
          ctx.lineWidth = 6;
          ctx.lineCap = 'round';
          ctx.beginPath(); ctx.moveTo(0, spineTop); ctx.lineTo(0, hipY); ctx.stroke();

          // Limbs
          const armL = pose.armL || [20, 30], armR = pose.armR || [20, 30];
          const shY = spineTop + 15;
          ctx.beginPath();
          ctx.moveTo(-8, shY);
          const elLx = -8 - Math.sin(armL[0] * Math.PI / 180) * 45;
          const elLy = shY + Math.cos(armL[0] * Math.PI / 180) * 45;
          ctx.lineTo(elLx, elLy);
          ctx.lineTo(elLx - Math.sin((armL[0] + armL[1]) * Math.PI / 180) * 40, elLy + Math.cos((armL[0] + armL[1]) * Math.PI / 180) * 40);
          ctx.stroke();

          ctx.beginPath();
          ctx.moveTo(8, shY);
          const elRx = 8 + Math.sin(armR[0] * Math.PI / 180) * 45;
          const elRy = shY + Math.cos(armR[0] * Math.PI / 180) * 45;
          ctx.lineTo(elRx, elRy);
          ctx.lineTo(elRx + Math.sin((armR[0] + armR[1]) * Math.PI / 180) * 40, elRy + Math.cos((armR[0] + armR[1]) * Math.PI / 180) * 40);
          ctx.stroke();

          const legL = pose.legL || [10, -10], legR = pose.legR || [10, -10];
          ctx.beginPath();
          ctx.moveTo(-10, hipY);
          const knLx = -10 - Math.sin(legL[0] * Math.PI / 180) * 65;
          const knLy = hipY + Math.cos(legL[0] * Math.PI / 180) * 65;
          ctx.lineTo(knLx, knLy);
          ctx.lineTo(knLx - Math.sin((legL[0] + legL[1]) * Math.PI / 180) * 60, knLy + Math.cos((legL[0] + legL[1]) * Math.PI / 180) * 60);
          ctx.stroke();

          ctx.beginPath();
          ctx.moveTo(10, hipY);
          const knRx = 10 + Math.sin(legR[0] * Math.PI / 180) * 65;
          const knRy = hipY + Math.cos(legR[0] * Math.PI / 180) * 65;
          ctx.lineTo(knRx, knRy);
          ctx.lineTo(knRx + Math.sin((legR[0] + legR[1]) * Math.PI / 180) * 60, knRy + Math.cos((legR[0] + legR[1]) * Math.PI / 180) * 60);
          ctx.stroke();

          ctx.restore();
        }}

        // Dual Displays
        ctx.fillStyle = '#0D1117'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(cx - 440, gy - 420, 360, 240, 8); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.roundRect(cx + 80, gy - 420, 360, 240, 8); ctx.fill(); ctx.stroke();

        // Screen 1: Terminal code lines
        for (let l = 0; l < 6; l++) {{
          ctx.fillStyle = (l === 1 || l === 4) ? '{ACCENT}' : '{CREAM}44';
          ctx.fillRect(cx - 420 + (l % 2) * 20, gy - 390 + l * 32, 140 + (l * 28) % 150, 10);
        }}

        // Screen 2: Real-time telemetry chart
        ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 3; ctx.beginPath();
        ctx.moveTo(cx + 100, gy - 220);
        ctx.lineTo(cx + 180, gy - 260);
        ctx.lineTo(cx + 260, gy - 240);
        ctx.lineTo(cx + 340, gy - 360);
        ctx.lineTo(cx + 420, gy - 380);
        ctx.stroke();

        // Stickman working at console
        drawStickman(cx - 80, gy - 160, {{ lookX: 0.8, lookY: -0.3, armL: [-25, 40], armR: [45, 30] }}, 1.35);
        """
        else:
            # 9:16 Shorts Workstation for PromptLogic (Practical Tech & Career Lab)
            return f"""
        // 9:16 Vertical Tech Workstation (PromptLogic)
        const gy = 1480;

        // Ambient radial background glow
        const rad = ctx.createRadialGradient(cx, 800, 40, cx, 800, W * 0.85);
        rad.addColorStop(0, '{ACCENT}22');
        rad.addColorStop(0.5, '{ACCENT}07');
        rad.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = rad;
        ctx.fillRect(0, 0, W, H);

        // Tech Blueprint Grid lines
        ctx.strokeStyle = '{BORDER}28';
        ctx.lineWidth = 1;
        for (let x = 60; x < W; x += 90) {{
          ctx.beginPath(); ctx.moveTo(x, 180); ctx.lineTo(x, gy + 100); ctx.stroke();
        }}
        for (let y = 200; y < gy + 100; y += 90) {{
          ctx.beginPath(); ctx.moveTo(60, y); ctx.lineTo(W - 60, y); ctx.stroke();
        }}

        // Top HUD Stage Bar (Zero Text on Graphics)
        ctx.fillStyle = '{SURFACE}';
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.roundRect(cx - 240, 180, 480, 56, 28);
        ctx.fill(); ctx.stroke();

        // Pulsing status beacon
        const pulseR = 9 + Math.sin(t * 6) * 3;
        ctx.fillStyle = '{SECONDARY}';
        ctx.beginPath(); ctx.arc(cx - 190, 208, pulseR, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = '{SECONDARY}44';
        ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(cx - 190, 208, pulseR + 8, 0, Math.PI * 2); ctx.stroke();

        // Step Counter Pill
        ctx.fillStyle = '{ACCENT}22';
        ctx.strokeStyle = '{ACCENT}';
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.roundRect(cx - 145, 190, 90, 36, 18);
        ctx.fill(); ctx.stroke();
        ctx.fillStyle = '{ACCENT}';
        ctx.beginPath(); ctx.arc(cx - 100, 208, 7, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = '{HIGHLIGHT}'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(cx - 100, 208, 11, 0, Math.PI * 2); ctx.stroke();

        // Live Telemetry Signal Bars
        for (let b = 0; b < 5; b++) {{
          const bh = 14 + (b * 5);
          ctx.fillStyle = (b <= (i % 5)) ? '{ACCENT}' : '{BORDER}';
          ctx.beginPath();
          ctx.roundRect(cx + 80 + b * 20, 222 - bh, 10, bh, 3);
          ctx.fill();
        }}

        // Baseline ground
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(60, gy);
        ctx.lineTo(W - 60, gy);
        ctx.stroke();

        // Subtle floor gradient
        const floorGrad = ctx.createLinearGradient(0, gy, 0, gy + 110);
        floorGrad.addColorStop(0, '{SURFACE}55');
        floorGrad.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = floorGrad;
        ctx.fillRect(60, gy, W - 120, 110);

        // Modern developer desk
        ctx.fillStyle = '{SURFACE}';
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.roundRect(cx - 430, gy - 360, 860, 26, 6);
        ctx.fill(); ctx.stroke();
        ctx.strokeStyle = '{ACCENT}44';
        ctx.beginPath();
        ctx.moveTo(cx - 420, gy - 358); ctx.lineTo(cx + 420, gy - 358); ctx.stroke();

        // Desk legs
        ctx.fillStyle = '{SURFACE}';
        ctx.fillRect(cx - 380, gy - 334, 24, 334);
        ctx.fillRect(cx + 356, gy - 334, 24, 334);

        // Tower on floor
        ctx.fillStyle = '#0F141C';
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.roundRect(cx + 280, gy - 260, 105, 260, 8);
        ctx.fill(); ctx.stroke();
        ctx.fillStyle = '{HIGHLIGHT}';
        ctx.fillRect(cx + 292, gy - 240, 4, 220);
        ctx.fillStyle = '{ACCENT}33';
        ctx.beginPath(); ctx.arc(cx + 348, gy - 130, 28, 0, Math.PI * 2); ctx.fill();

        // Desk props: Keyboard, mouse, coffee
        ctx.fillStyle = '#21262D';
        ctx.beginPath(); ctx.roundRect(cx - 120, gy - 378, 240, 16, 4); ctx.fill();
        ctx.beginPath(); ctx.roundRect(cx + 150, gy - 374, 34, 12, 6); ctx.fill();
        // Steaming mug
        ctx.fillStyle = '{CREAM}';
        ctx.beginPath(); ctx.roundRect(cx - 240, gy - 395, 36, 34, 4); ctx.fill();
        ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(cx - 240, gy - 378, 12, Math.PI * 0.5, Math.PI * 1.5); ctx.stroke();
        // Steam wisp
        ctx.strokeStyle = '{CREAM}44'; ctx.lineWidth = 2; ctx.beginPath();
        ctx.moveTo(cx - 222, gy - 400);
        ctx.quadraticCurveTo(cx - 216 + Math.sin(t * 4) * 8, gy - 425, cx - 224, gy - 450);
        ctx.stroke();

        // Dual Monitors on Desk
        // Left Screen: Code / Logic editor
        ctx.fillStyle = '#0D1117'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(cx - 390, gy - 680, 360, 290, 10); ctx.fill(); ctx.stroke();
        // Window dots
        for (let d = 0; d < 3; d++) {{
          ctx.fillStyle = (d === 0) ? '#F85149' : ((d === 1) ? '#D29922' : '#3FB950');
          ctx.beginPath(); ctx.arc(cx - 370 + d * 18, gy - 662, 5, 0, Math.PI * 2); ctx.fill();
        }}
        // Code lines syntax colored
        for (let l = 0; l < 7; l++) {{
          const isKey = (l === 0 || l === 3);
          ctx.fillStyle = isKey ? '{ACCENT}' : (l === 5 ? '{SECONDARY}' : '{CREAM}44');
          ctx.fillRect(cx - 365 + (l % 3) * 16, gy - 635 + l * 32, 120 + (l * 28) % 180, 8);
        }}
        // Blinking cursor
        if ((t % 0.8) < 0.4) {{
          ctx.fillStyle = '{ACCENT}';
          ctx.fillRect(cx - 365 + 140, gy - 635 + 6 * 32, 8, 14);
        }}

        // Right Screen: Telemetry / Knowledge Graph / Data Engine
        ctx.fillStyle = '#0D1117'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(cx + 30, gy - 680, 360, 290, 10); ctx.fill(); ctx.stroke();
        for (let d = 0; d < 3; d++) {{
          ctx.fillStyle = (d === 0) ? '#F85149' : ((d === 1) ? '#D29922' : '#3FB950');
          ctx.beginPath(); ctx.arc(cx + 50 + d * 18, gy - 662, 5, 0, Math.PI * 2); ctx.fill();
        }}

        // Stickman Drawing Function
        function drawStickman(sx, sy, pose = {{}}, scale = 1.35) {{
          ctx.save();
          ctx.translate(sx, sy);
          ctx.scale(scale, scale);

          const headR = 34;
          const spineTop = -80;
          const hipY = 20;

          // Head glow & circle
          ctx.fillStyle = '{ACCENT}30';
          ctx.beginPath(); ctx.arc(0, spineTop - headR - 12, headR + 14, 0, Math.PI * 2); ctx.fill();
          ctx.strokeStyle = '{CREAM}';
          ctx.fillStyle = '{BG}';
          ctx.lineWidth = 5;
          ctx.beginPath(); ctx.arc(0, spineTop - headR - 12, headR, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

          // Expressive eyes
          const lookX = pose.lookX || 0, lookY = pose.lookY || 0;
          ctx.fillStyle = '{ACCENT}';
          ctx.beginPath();
          ctx.arc(-9 + lookX * 5, spineTop - headR - 14 + lookY * 4, 5, 0, Math.PI * 2);
          ctx.arc(9 + lookX * 5, spineTop - headR - 14 + lookY * 4, 5, 0, Math.PI * 2);
          ctx.fill();

          // Spine
          ctx.strokeStyle = '{CREAM}';
          ctx.lineWidth = 6;
          ctx.lineCap = 'round';
          ctx.beginPath(); ctx.moveTo(0, spineTop); ctx.lineTo(0, hipY); ctx.stroke();

          // Limbs
          const armL = pose.armL || [20, 30], armR = pose.armR || [20, 30];
          const shY = spineTop + 15;
          ctx.beginPath();
          ctx.moveTo(-8, shY);
          const elLx = -8 - Math.sin(armL[0] * Math.PI / 180) * 45;
          const elLy = shY + Math.cos(armL[0] * Math.PI / 180) * 45;
          ctx.lineTo(elLx, elLy);
          ctx.lineTo(elLx - Math.sin((armL[0] + armL[1]) * Math.PI / 180) * 40, elLy + Math.cos((armL[0] + armL[1]) * Math.PI / 180) * 40);
          ctx.stroke();

          ctx.beginPath();
          ctx.moveTo(8, shY);
          const elRx = 8 + Math.sin(armR[0] * Math.PI / 180) * 45;
          const elRy = shY + Math.cos(armR[0] * Math.PI / 180) * 45;
          ctx.lineTo(elRx, elRy);
          ctx.lineTo(elRx + Math.sin((armR[0] + armR[1]) * Math.PI / 180) * 40, elRy + Math.cos((armR[0] + armR[1]) * Math.PI / 180) * 40);
          ctx.stroke();

          const legL = pose.legL || [10, -10], legR = pose.legR || [10, -10];
          ctx.beginPath();
          ctx.moveTo(-10, hipY);
          const knLx = -10 - Math.sin(legL[0] * Math.PI / 180) * 65;
          const knLy = hipY + Math.cos(legL[0] * Math.PI / 180) * 65;
          ctx.lineTo(knLx, knLy);
          ctx.lineTo(knLx - Math.sin((legL[0] + legL[1]) * Math.PI / 180) * 60, knLy + Math.cos((legL[0] + legL[1]) * Math.PI / 180) * 60);
          ctx.stroke();

          ctx.beginPath();
          ctx.moveTo(10, hipY);
          const knRx = 10 + Math.sin(legR[0] * Math.PI / 180) * 65;
          const knRy = hipY + Math.cos(legR[0] * Math.PI / 180) * 65;
          ctx.lineTo(knRx, knRy);
          ctx.lineTo(knRx + Math.sin((legR[0] + legR[1]) * Math.PI / 180) * 60, knRy + Math.cos((legR[0] + legR[1]) * Math.PI / 180) * 60);
          ctx.stroke();

          ctx.restore();
        }}

        // Dynamic Center Stage & Holographic HUD Cards (y: 260 to 740)
        const mode = i % 8;
        if (mode === 0) {{
          // Mode 0: The Hook - Central Holographic System Core
          ctx.fillStyle = '{SURFACE}F2'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
          ctx.beginPath(); ctx.roundRect(cx - 390, 260, 780, 460, 16); ctx.fill(); ctx.stroke();

          // 3 Interconnected Holographic Core Nodes
          const nodes = [
            {{ x: cx - 220, y: 440, c: '{ACCENT}' }},
            {{ x: cx, y: 380, c: '{HIGHLIGHT}' }},
            {{ x: cx + 220, y: 460, c: '{SECONDARY}' }},
          ];
          ctx.strokeStyle = '{ACCENT}66'; ctx.lineWidth = 4; ctx.beginPath();
          ctx.moveTo(nodes[0].x, nodes[0].y);
          ctx.quadraticCurveTo(cx, 510, nodes[2].x, nodes[2].y);
          ctx.moveTo(nodes[0].x, nodes[0].y); ctx.lineTo(nodes[1].x, nodes[1].y);
          ctx.lineTo(nodes[2].x, nodes[2].y);
          ctx.stroke();

          nodes.forEach((n, idx) => {{
            const ringR = 36 + Math.sin(t * 5 + idx) * 6;
            ctx.fillStyle = n.c + '33';
            ctx.beginPath(); ctx.arc(n.x, n.y, ringR + 14, 0, Math.PI * 2); ctx.fill();
            ctx.fillStyle = n.c;
            ctx.beginPath(); ctx.arc(n.x, n.y, 34, 0, Math.PI * 2); ctx.fill();
            ctx.strokeStyle = '{CREAM}'; ctx.lineWidth = 3;
            ctx.beginPath(); ctx.arc(n.x, n.y, 34, 0, Math.PI * 2); ctx.stroke();
          }});

          // Right monitor shows knowledge graph
          for (let n = 0; n < 4; n++) {{
            const an = n * (Math.PI / 2) + t * 2;
            const nx = cx + 210 + Math.cos(an) * 60, ny = gy - 540 + Math.sin(an) * 45;
            ctx.fillStyle = '{ACCENT}'; ctx.beginPath(); ctx.arc(nx, ny, 10, 0, Math.PI * 2); ctx.fill();
          }}

          // Seated Developer at Workstation
          drawStickman(cx, gy - 240, {{ lookX: 0.6, lookY: -0.8, armL: [-35, 60], armR: [35, 60] }}, 1.3);
        }} else if (mode === 1) {{
          // Mode 1: Manual Chaos & Bottleneck
          ctx.fillStyle = '{SURFACE}F2'; ctx.strokeStyle = '#D29922'; ctx.lineWidth = 3;
          ctx.beginPath(); ctx.roundRect(cx - 390, 260, 780, 460, 16); ctx.fill(); ctx.stroke();

          // Exploded manual task cards with warning alerts
          for (let c = 0; c < 3; c++) {{
            const ox = cx - 240 + c * 240, oy = 430 + (c % 2) * 50;
            ctx.fillStyle = '#0F141C'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 2;
            ctx.beginPath(); ctx.roundRect(ox - 80, oy - 90, 160, 180, 8); ctx.fill(); ctx.stroke();
            // Red warning beacon
            ctx.fillStyle = '#F85149';
            ctx.beginPath(); ctx.arc(ox, oy - 45, 14, 0, Math.PI * 2); ctx.fill();
            // Scribbled manual lines
            ctx.strokeStyle = '{CREAM}33'; ctx.lineWidth = 3;
            for (let l = 0; l < 3; l++) {{
              ctx.beginPath(); ctx.moveTo(ox - 50, oy + l * 20); ctx.lineTo(ox + 50, oy + l * 20); ctx.stroke();
            }}
          }}

          // Broken red connector line
          ctx.strokeStyle = '#F85149'; ctx.lineWidth = 4; ctx.setLineDash([12, 8]);
          ctx.beginPath(); ctx.moveTo(cx - 240, 560); ctx.lineTo(cx + 240, 560); ctx.stroke();
          ctx.setLineDash([]);

          // Stickman analyzing bottleneck
          drawStickman(cx - 200, gy - 207, {{ lookX: 1, lookY: -0.6, armL: [-40, -40], armR: [20, 20] }}, 1.35);
        }} else if (mode === 2) {{
          // Mode 2: Automated Architecture Engine
          ctx.fillStyle = '{SURFACE}F2'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
          ctx.beginPath(); ctx.roundRect(cx - 390, 260, 780, 460, 16); ctx.fill(); ctx.stroke();

          // Central processor chip
          ctx.fillStyle = '#0F141C'; ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 4;
          ctx.beginPath(); ctx.roundRect(cx - 90, 400, 180, 180, 16); ctx.fill(); ctx.stroke();

          // Chip pins
          for (let p = 0; p < 4; p++) {{
            ctx.fillStyle = '{ACCENT}';
            ctx.fillRect(cx - 110, 430 + p * 34, 18, 8);
            ctx.fillRect(cx + 92, 430 + p * 34, 18, 8);
          }}

          // Pulsing core beacon
          ctx.fillStyle = '{SECONDARY}';
          ctx.beginPath(); ctx.arc(cx, 490, 32 + Math.sin(t * 8) * 6, 0, Math.PI * 2); ctx.fill();

          // Streaming bus packets
          const packetPhase = (t * 220) % 360;
          ctx.fillStyle = '{HIGHLIGHT}';
          ctx.beginPath(); ctx.arc(cx - 280 + packetPhase, 450, 12, 0, Math.PI * 2); ctx.fill();
          ctx.beginPath(); ctx.arc(cx - 280 + packetPhase, 530, 12, 0, Math.PI * 2); ctx.fill();

          // Stickman presenting engine
          drawStickman(cx - 240, gy - 207, {{ lookX: 1, lookY: -0.5, armL: [-20, 20], armR: [70, -60] }}, 1.35);
        }} else if (mode === 3) {{
          // Mode 3: Step 1 - Ingestion & Metadata Rules
          ctx.fillStyle = '{SURFACE}F2'; ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 3;
          ctx.beginPath(); ctx.roundRect(cx - 390, 260, 780, 460, 16); ctx.fill(); ctx.stroke();

          // Step 1 Badge Header (Geometric Pip - Zero Text)
          ctx.fillStyle = '{ACCENT}25'; ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.roundRect(cx - 350, 290, 110, 44, 22); ctx.fill(); ctx.stroke();
          ctx.fillStyle = '{ACCENT}'; ctx.beginPath(); ctx.arc(cx - 295, 312, 8, 0, Math.PI * 2); ctx.fill();

          // Ingestion Funnel / Filter Prism
          ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 4;
          ctx.beginPath();
          ctx.moveTo(cx - 180, 410); ctx.lineTo(cx - 20, 490); ctx.lineTo(cx - 180, 570); ctx.closePath();
          ctx.fillStyle = '{ACCENT}20'; ctx.fill(); ctx.stroke();

          // 3 Categorized Output Trays
          const trays = ['{ACCENT}', '{SECONDARY}', '{HIGHLIGHT}'];
          trays.forEach((tc, idx) => {{
            const ty = 410 + idx * 75;
            ctx.fillStyle = '#0F141C'; ctx.strokeStyle = tc; ctx.lineWidth = 2.5;
            ctx.beginPath(); ctx.roundRect(cx + 90, ty, 200, 55, 8); ctx.fill(); ctx.stroke();
            ctx.fillStyle = tc; ctx.beginPath(); ctx.arc(cx + 125, ty + 28, 10, 0, Math.PI * 2); ctx.fill();
            // Data bar
            ctx.fillStyle = '{CREAM}44'; ctx.fillRect(cx + 155, ty + 24, 110, 8);
          }});

          drawStickman(cx - 220, gy - 207, {{ lookX: 1, lookY: -0.4, armL: [-15, 20], armR: [65, -50] }}, 1.35);
        }} else if (mode === 4) {{
          // Mode 4: Step 2 - Dynamic Dataview Query Table
          ctx.fillStyle = '{SURFACE}F2'; ctx.strokeStyle = '{HIGHLIGHT}'; ctx.lineWidth = 3;
          ctx.beginPath(); ctx.roundRect(cx - 390, 260, 780, 460, 16); ctx.fill(); ctx.stroke();

          // Step 2 Badge Header (Geometric Dual Pips - Zero Text)
          ctx.fillStyle = '{HIGHLIGHT}25'; ctx.strokeStyle = '{HIGHLIGHT}'; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.roundRect(cx - 350, 290, 110, 44, 22); ctx.fill(); ctx.stroke();
          ctx.fillStyle = '{HIGHLIGHT}';
          ctx.beginPath(); ctx.arc(cx - 307, 312, 7, 0, Math.PI * 2); ctx.fill();
          ctx.beginPath(); ctx.arc(cx - 283, 312, 7, 0, Math.PI * 2); ctx.fill();

          // Dynamic Table Rows with Green Status Checkmarks
          for (let r = 0; r < 4; r++) {{
            const ry = 370 + r * 74;
            const isScanned = ((Math.floor(t * 3) % 4) === r);
            ctx.fillStyle = isScanned ? '{HIGHLIGHT}22' : '#0F141C';
            ctx.strokeStyle = isScanned ? '{HIGHLIGHT}' : '{BORDER}'; ctx.lineWidth = 2;
            ctx.beginPath(); ctx.roundRect(cx - 320, ry, 640, 58, 8); ctx.fill(); ctx.stroke();

            // Status check circle
            ctx.fillStyle = '{SECONDARY}';
            ctx.beginPath(); ctx.arc(cx - 280, ry + 29, 14, 0, Math.PI * 2); ctx.fill();
            ctx.strokeStyle = '{CREAM}'; ctx.lineWidth = 2.5; ctx.beginPath();
            ctx.moveTo(cx - 286, ry + 29); ctx.lineTo(cx - 281, ry + 35); ctx.lineTo(cx - 273, ry + 23); ctx.stroke();

            // Data columns
            ctx.fillStyle = '{CREAM}'; ctx.fillRect(cx - 240, ry + 25, 120, 8);
            ctx.fillStyle = '{ACCENT}'; ctx.fillRect(cx - 90, ry + 25, 90, 8);
            ctx.fillStyle = '{CREAM}44'; ctx.fillRect(cx + 120, ry + 25, 140, 8);
          }}

          drawStickman(cx + 220, gy - 207, {{ lookX: -1, lookY: -0.4, armL: [60, -50], armR: [-20, 20] }}, 1.35);
        }} else if (mode === 5) {{
          // Mode 5: Step 3 - Visual Canvas & Interconnected Neural Graph
          ctx.fillStyle = '{SURFACE}F2'; ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 3;
          ctx.beginPath(); ctx.roundRect(cx - 390, 260, 780, 460, 16); ctx.fill(); ctx.stroke();

          // Step 3 Badge Header (Geometric Triple Pips - Zero Text)
          ctx.fillStyle = '{SECONDARY}25'; ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.roundRect(cx - 350, 290, 110, 44, 22); ctx.fill(); ctx.stroke();
          ctx.fillStyle = '{SECONDARY}';
          ctx.beginPath(); ctx.arc(cx - 315, 312, 6, 0, Math.PI * 2); ctx.fill();
          ctx.beginPath(); ctx.arc(cx - 295, 312, 6, 0, Math.PI * 2); ctx.fill();
          ctx.beginPath(); ctx.arc(cx - 275, 312, 6, 0, Math.PI * 2); ctx.fill();

          // 7-Node Neural Graph Network
          const graphNodes = [
            {{ x: cx - 180, y: 440, c: '{ACCENT}' }},
            {{ x: cx - 40, y: 390, c: '{HIGHLIGHT}' }},
            {{ x: cx + 110, y: 430, c: '{SECONDARY}' }},
            {{ x: cx + 220, y: 510, c: '{ACCENT}' }},
            {{ x: cx + 70, y: 580, c: '{HIGHLIGHT}' }},
            {{ x: cx - 90, y: 560, c: '{SECONDARY}' }},
            {{ x: cx - 220, y: 550, c: '{CREAM}' }},
          ];

          // Connecting links
          ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
          for (let a = 0; a < graphNodes.length; a++) {{
            const b = (a + 1) % graphNodes.length;
            ctx.beginPath(); ctx.moveTo(graphNodes[a].x, graphNodes[a].y); ctx.lineTo(graphNodes[b].x, graphNodes[b].y); ctx.stroke();
            if (a % 2 === 0) {{
              const c = (a + 3) % graphNodes.length;
              ctx.beginPath(); ctx.moveTo(graphNodes[a].x, graphNodes[a].y); ctx.lineTo(graphNodes[c].x, graphNodes[c].y); ctx.stroke();
            }}
          }}

          // Nodes with pulsing rings
          graphNodes.forEach((gn, idx) => {{
            const pulse = 16 + Math.sin(t * 6 + idx) * 4;
            ctx.fillStyle = gn.c + '33';
            ctx.beginPath(); ctx.arc(gn.x, gn.y, pulse + 10, 0, Math.PI * 2); ctx.fill();
            ctx.fillStyle = gn.c;
            ctx.beginPath(); ctx.arc(gn.x, gn.y, 18, 0, Math.PI * 2); ctx.fill();
          }});

          drawStickman(cx - 240, gy - 207, {{ lookX: 1, lookY: -0.5, armL: [-20, 20], armR: [70, -60] }}, 1.35);
        }} else if (mode === 6) {{
          // Mode 6: Performance Jump - Telemetry Tachometer / Speedometer
          ctx.fillStyle = '{SURFACE}F2'; ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 3;
          ctx.beginPath(); ctx.roundRect(cx - 390, 260, 780, 460, 16); ctx.fill(); ctx.stroke();

          // Circular Tachometer
          const dialX = cx, dialY = 490, dialR = 150;
          ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 18; ctx.beginPath();
          ctx.arc(dialX, dialY, dialR, Math.PI * 0.8, Math.PI * 2.2); ctx.stroke();

          // Active glowing sector
          const speedSweep = Math.min(Math.PI * 2.2, Math.PI * 0.8 + (Math.PI * 1.4 * 0.92));
          ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 18; ctx.beginPath();
          ctx.arc(dialX, dialY, dialR, Math.PI * 0.8, speedSweep); ctx.stroke();

          // Tachometer needle
          ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 5; ctx.lineCap = 'round';
          ctx.beginPath();
          ctx.moveTo(dialX, dialY);
          ctx.lineTo(dialX + Math.cos(speedSweep) * (dialR - 15), dialY + Math.sin(speedSweep) * (dialR - 15));
          ctx.stroke();

          // Center cap
          ctx.fillStyle = '{CREAM}';
          ctx.beginPath(); ctx.arc(dialX, dialY, 18, 0, Math.PI * 2); ctx.fill();

          // Performance latency comparison bars
          ctx.fillStyle = '#F8514933'; ctx.fillRect(cx - 260, 310, 220, 26);
          ctx.fillStyle = '#F85149'; ctx.fillRect(cx - 260, 310, 190, 26);
          ctx.fillStyle = '{SECONDARY}33'; ctx.fillRect(cx + 40, 310, 220, 26);
          ctx.fillStyle = '{SECONDARY}'; ctx.fillRect(cx + 40, 310, 35, 26);

          drawStickman(cx - 240, gy - 207, {{ lookX: 1, lookY: -0.6, armL: [-30, 20], armR: [55, -60] }}, 1.35);
        }} else {{
          // Mode 7: Autopilot Mastery & Leverage
          ctx.fillStyle = '{SURFACE}F2'; ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 3;
          ctx.beginPath(); ctx.roundRect(cx - 390, 260, 780, 460, 16); ctx.fill(); ctx.stroke();

          // Infinite Leverage Infinity Symbol (∞)
          ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 14; ctx.beginPath();
          for (let a = 0; a < Math.PI * 2; a += 0.05) {{
            const scale = 2 / (3 - Math.cos(2 * a));
            const ix = cx + scale * Math.cos(a) * 160;
            const iy = 490 + scale * Math.sin(2 * a) * 80;
            if (a === 0) ctx.moveTo(ix, iy); else ctx.lineTo(ix, iy);
          }}
          ctx.stroke();

          // Traveling glowing pulse around loop
          const loopT = t * 3;
          const scaleL = 2 / (3 - Math.cos(2 * loopT));
          const px = cx + scaleL * Math.cos(loopT) * 160;
          const py = 490 + scaleL * Math.sin(2 * loopT) * 80;
          ctx.fillStyle = '{SECONDARY}';
          ctx.beginPath(); ctx.arc(px, py, 22, 0, Math.PI * 2); ctx.fill();

          // Leaning back in chair celebrating mastery
          drawStickman(cx, gy - 230, {{ lookX: 0, lookY: -0.5, armL: [-70, -70], armR: [-70, -70] }}, 1.35);
        }}
        """
    else:
        # cid == "backpage" (The Back Page: Historical Noir, Archival Investigation)
        if is_long:
            # 16:9 Editorial Study for Back Page
            return f"""
        // 16:9 Widescreen Archival Study (The Back Page)
        const gy = 760;

        // Ambient vintage radial glow
        const rad = ctx.createRadialGradient(cx, gy - 260, 60, cx, gy - 260, W * 0.7);
        rad.addColorStop(0, '{ACCENT}18');
        rad.addColorStop(0.6, '{ACCENT}05');
        rad.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = rad;
        ctx.fillRect(0, 0, W, H);

        // Ground baseline
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(80, gy); ctx.lineTo(W - 80, gy); ctx.stroke();

        // Mahogany Investigation Table
        ctx.fillStyle = '{SURFACE}';
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.roundRect(cx - 520, gy - 160, 1040, 26, 6);
        ctx.fill(); ctx.stroke();

        // Table pylons
        ctx.fillStyle = '{SURFACE}';
        ctx.fillRect(cx - 460, gy - 134, 28, 134);
        ctx.fillRect(cx + 432, gy - 134, 28, 134);

        // Corkboard pin wall behind desk
        ctx.fillStyle = '#16191E';
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.roundRect(cx - 480, gy - 460, 960, 280, 12);
        ctx.fill(); ctx.stroke();

        // Evidence pins & connecting red thread
        const pins = [
          {{ x: cx - 360, y: gy - 360 }},
          {{ x: cx - 140, y: gy - 410 }},
          {{ x: cx + 120, y: gy - 340 }},
          {{ x: cx + 340, y: gy - 390 }},
        ];
        ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 3; ctx.beginPath();
        ctx.moveTo(pins[0].x, pins[0].y);
        pins.slice(1).forEach(p => ctx.lineTo(p.x, p.y));
        ctx.stroke();

        pins.forEach((p, idx) => {{
          ctx.fillStyle = (idx === 1) ? '{ACCENT}' : '{CREAM}';
          ctx.beginPath(); ctx.arc(p.x, p.y, 8, 0, Math.PI * 2); ctx.fill();
        }});

        function drawStickman(sx, sy, pose = {{}}, scale = 1.35) {{
          ctx.save();
          ctx.translate(sx, sy);
          ctx.scale(scale, scale);

          const headR = 34;
          const spineTop = -85;
          const hipY = 25;

          // Head ambient glow
          ctx.fillStyle = '{ACCENT}25';
          ctx.beginPath(); ctx.arc(0, spineTop - headR - 12, headR + 14, 0, Math.PI * 2); ctx.fill();

          // Head circle
          ctx.strokeStyle = '{CREAM}';
          ctx.fillStyle = '{BG}';
          ctx.lineWidth = 4.5;
          ctx.beginPath(); ctx.arc(0, spineTop - headR - 12, headR, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

          // Expressive eyes
          const lookX = pose.lookX || 0, lookY = pose.lookY || 0;
          ctx.fillStyle = '{ACCENT}';
          ctx.beginPath();
          ctx.arc(-9 + lookX * 5, spineTop - headR - 14 + lookY * 4, 5, 0, Math.PI * 2);
          ctx.arc(9 + lookX * 5, spineTop - headR - 14 + lookY * 4, 5, 0, Math.PI * 2);
          ctx.fill();

          // Spine
          ctx.strokeStyle = '{CREAM}';
          ctx.lineWidth = 6;
          ctx.lineCap = 'round';
          ctx.beginPath(); ctx.moveTo(0, spineTop); ctx.lineTo(0, hipY); ctx.stroke();

          // Limbs
          const armL = pose.armL || [20, 30], armR = pose.armR || [20, 30];
          const shY = spineTop + 15;
          ctx.beginPath();
          ctx.moveTo(-8, shY);
          const elLx = -8 - Math.sin(armL[0] * Math.PI / 180) * 45;
          const elLy = shY + Math.cos(armL[0] * Math.PI / 180) * 45;
          ctx.lineTo(elLx, elLy);
          ctx.lineTo(elLx - Math.sin((armL[0] + armL[1]) * Math.PI / 180) * 40, elLy + Math.cos((armL[0] + armL[1]) * Math.PI / 180) * 40);
          ctx.stroke();

          ctx.beginPath();
          ctx.moveTo(8, shY);
          const elRx = 8 + Math.sin(armR[0] * Math.PI / 180) * 45;
          const elRy = shY + Math.cos(armR[0] * Math.PI / 180) * 45;
          ctx.lineTo(elRx, elRy);
          ctx.lineTo(elRx + Math.sin((armR[0] + armR[1]) * Math.PI / 180) * 40, elRy + Math.cos((armR[0] + armR[1]) * Math.PI / 180) * 40);
          ctx.stroke();

          const legL = pose.legL || [10, -10], legR = pose.legR || [10, -10];
          ctx.beginPath();
          ctx.moveTo(-10, hipY);
          const knLx = -10 - Math.sin(legL[0] * Math.PI / 180) * 65;
          const knLy = hipY + Math.cos(legL[0] * Math.PI / 180) * 65;
          ctx.lineTo(knLx, knLy);
          ctx.lineTo(knLx - Math.sin((legL[0] + legL[1]) * Math.PI / 180) * 60, knLy + Math.cos((legL[0] + legL[1]) * Math.PI / 180) * 60);
          ctx.stroke();

          ctx.beginPath();
          ctx.moveTo(10, hipY);
          const knRx = 10 + Math.sin(legR[0] * Math.PI / 180) * 65;
          const knRy = hipY + Math.cos(legR[0] * Math.PI / 180) * 65;
          ctx.lineTo(knRx, knRy);
          ctx.lineTo(knRx + Math.sin((legR[0] + legR[1]) * Math.PI / 180) * 60, knRy + Math.cos((legR[0] + legR[1]) * Math.PI / 180) * 60);
          ctx.stroke();

          ctx.restore();
        }}

        // Investigator stickman inspecting evidence
        drawStickman(cx - 240, gy - 207, {{ lookX: 0.8, lookY: -0.4, armL: [-35, 60], armR: [35, 60] }}, 1.35);
        """
        else:
            # 9:16 Shorts Noir Study for Back Page
            return f"""
        // 9:16 Vertical Archival Study (The Back Page)
        const gy = 1480;

        // Ambient amber radial glow
        const rad = ctx.createRadialGradient(cx, 800, 40, cx, 800, W * 0.85);
        rad.addColorStop(0, '{ACCENT}22');
        rad.addColorStop(0.5, '{ACCENT}06');
        rad.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = rad;
        ctx.fillRect(0, 0, W, H);

        // Top HUD Dossier Header (Zero Text on Graphics)
        ctx.fillStyle = '{SURFACE}';
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.roundRect(cx - 240, 180, 480, 56, 28);
        ctx.fill(); ctx.stroke();

        // Pulsing wax-red beacon
        const pulseR = 9 + Math.sin(t * 6) * 3;
        ctx.fillStyle = '{SECONDARY}';
        ctx.beginPath(); ctx.arc(cx - 190, 208, pulseR, 0, Math.PI * 2); ctx.fill();

        // Case File Number Pill
        ctx.fillStyle = '{ACCENT}22';
        ctx.strokeStyle = '{ACCENT}';
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.roundRect(cx - 145, 190, 90, 36, 18);
        ctx.fill(); ctx.stroke();
        ctx.fillStyle = '{ACCENT}';
        ctx.beginPath(); ctx.arc(cx - 100, 208, 7, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = '{HIGHLIGHT}'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(cx - 100, 208, 11, 0, Math.PI * 2); ctx.stroke();

        // Archival Index Bars
        for (let b = 0; b < 5; b++) {{
          const bh = 14 + (b * 5);
          ctx.fillStyle = (b <= (i % 5)) ? '{ACCENT}' : '{BORDER}';
          ctx.beginPath();
          ctx.roundRect(cx + 80 + b * 20, 222 - bh, 10, bh, 3);
          ctx.fill();
        }}

        // Baseline ground
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(60, gy); ctx.lineTo(W - 60, gy); ctx.stroke();

        // Desk
        ctx.fillStyle = '{SURFACE}';
        ctx.strokeStyle = '{BORDER}';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.roundRect(cx - 430, gy - 360, 860, 26, 6);
        ctx.fill(); ctx.stroke();

        // Desk legs
        ctx.fillStyle = '{SURFACE}';
        ctx.fillRect(cx - 380, gy - 334, 24, 334);
        ctx.fillRect(cx + 356, gy - 334, 24, 334);

        // Banker's Desk Lamp with warm amber glow
        ctx.fillStyle = '{BORDER}';
        ctx.fillRect(cx - 320, gy - 440, 14, 80);
        ctx.fillStyle = '{ACCENT}';
        ctx.beginPath(); ctx.roundRect(cx - 350, gy - 460, 74, 26, 6); ctx.fill();
        // Warm light cone
        const lampCone = ctx.createRadialGradient(cx - 313, gy - 440, 10, cx - 313, gy - 440, 240);
        lampCone.addColorStop(0, '{ACCENT}33');
        lampCone.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = lampCone;
        ctx.beginPath(); ctx.moveTo(cx - 313, gy - 440); ctx.lineTo(cx - 430, gy - 360); ctx.lineTo(cx - 180, gy - 360); ctx.closePath(); ctx.fill();

        function drawStickman(sx, sy, pose = {{}}, scale = 1.35) {{
          ctx.save();
          ctx.translate(sx, sy);
          ctx.scale(scale, scale);

          const headR = 34;
          const spineTop = -80;
          const hipY = 20;

          // Head glow & circle
          ctx.fillStyle = '{ACCENT}28';
          ctx.beginPath(); ctx.arc(0, spineTop - headR - 12, headR + 14, 0, Math.PI * 2); ctx.fill();
          ctx.strokeStyle = '{CREAM}';
          ctx.fillStyle = '{BG}';
          ctx.lineWidth = 5;
          ctx.beginPath(); ctx.arc(0, spineTop - headR - 12, headR, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

          // Expressive eyes
          const lookX = pose.lookX || 0, lookY = pose.lookY || 0;
          ctx.fillStyle = '{ACCENT}';
          ctx.beginPath();
          ctx.arc(-9 + lookX * 5, spineTop - headR - 14 + lookY * 4, 5, 0, Math.PI * 2);
          ctx.arc(9 + lookX * 5, spineTop - headR - 14 + lookY * 4, 5, 0, Math.PI * 2);
          ctx.fill();

          // Spine
          ctx.strokeStyle = '{CREAM}';
          ctx.lineWidth = 6;
          ctx.lineCap = 'round';
          ctx.beginPath(); ctx.moveTo(0, spineTop); ctx.lineTo(0, hipY); ctx.stroke();

          // Limbs
          const armL = pose.armL || [20, 30], armR = pose.armR || [20, 30];
          const shY = spineTop + 15;
          ctx.beginPath();
          ctx.moveTo(-8, shY);
          const elLx = -8 - Math.sin(armL[0] * Math.PI / 180) * 45;
          const elLy = shY + Math.cos(armL[0] * Math.PI / 180) * 45;
          ctx.lineTo(elLx, elLy);
          ctx.lineTo(elLx - Math.sin((armL[0] + armL[1]) * Math.PI / 180) * 40, elLy + Math.cos((armL[0] + armL[1]) * Math.PI / 180) * 40);
          ctx.stroke();

          ctx.beginPath();
          ctx.moveTo(8, shY);
          const elRx = 8 + Math.sin(armR[0] * Math.PI / 180) * 45;
          const elRy = shY + Math.cos(armR[0] * Math.PI / 180) * 45;
          ctx.lineTo(elRx, elRy);
          ctx.lineTo(elRx + Math.sin((armR[0] + armR[1]) * Math.PI / 180) * 40, elRy + Math.cos((armR[0] + armR[1]) * Math.PI / 180) * 40);
          ctx.stroke();

          const legL = pose.legL || [10, -10], legR = pose.legR || [10, -10];
          ctx.beginPath();
          ctx.moveTo(-10, hipY);
          const knLx = -10 - Math.sin(legL[0] * Math.PI / 180) * 65;
          const knLy = hipY + Math.cos(legL[0] * Math.PI / 180) * 65;
          ctx.lineTo(knLx, knLy);
          ctx.lineTo(knLx - Math.sin((legL[0] + legL[1]) * Math.PI / 180) * 60, knLy + Math.cos((legL[0] + legL[1]) * Math.PI / 180) * 60);
          ctx.stroke();

          ctx.beginPath();
          ctx.moveTo(10, hipY);
          const knRx = 10 + Math.sin(legR[0] * Math.PI / 180) * 65;
          const knRy = hipY + Math.cos(legR[0] * Math.PI / 180) * 65;
          ctx.lineTo(knRx, knRy);
          ctx.lineTo(knRx + Math.sin((legR[0] + legR[1]) * Math.PI / 180) * 60, knRy + Math.cos((legR[0] + legR[1]) * Math.PI / 180) * 60);
          ctx.stroke();

          ctx.restore();
        }}

        // Center Stage Archival Pinboard Card (y: 260 to 740)
        ctx.fillStyle = '{SURFACE}F2'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(cx - 390, 260, 780, 460, 16); ctx.fill(); ctx.stroke();

        // Historical Evidence Board with Red Connecting String
        const mode = i % 8;
        if (mode === 0) {{
          // Mode 0: The Grand Mystery - Celestial Orbit / Global Map Grid
          ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.ellipse(cx, 490, 240, 110, 0, 0, Math.PI * 2); ctx.stroke();
          ctx.beginPath(); ctx.ellipse(cx, 490, 110, 240, 0, 0, Math.PI * 2); ctx.stroke();

          // Glowing central antique compass rose
          ctx.fillStyle = '{ACCENT}';
          ctx.beginPath(); ctx.arc(cx, 490, 36, 0, Math.PI * 2); ctx.fill();
          ctx.strokeStyle = '{CREAM}'; ctx.lineWidth = 4;
          ctx.beginPath(); ctx.arc(cx, 490, 48, 0, Math.PI * 2); ctx.stroke();

          drawStickman(cx - 220, gy - 207, {{ lookX: 1, lookY: -0.6, armL: [-30, 20], armR: [65, -50] }}, 1.35);
        }} else {{
          // Evidence files linked by red string
          const pins = [
            {{ x: cx - 240, y: 390 }},
            {{ x: cx - 60, y: 460 }},
            {{ x: cx + 140, y: 380 }},
            {{ x: cx + 220, y: 550 }},
          ];
          ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 4; ctx.beginPath();
          ctx.moveTo(pins[0].x, pins[0].y);
          pins.slice(1).forEach(p => ctx.lineTo(p.x, p.y));
          ctx.stroke();

          pins.forEach((p, idx) => {{
            ctx.fillStyle = '{SURFACE}'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 2;
            ctx.beginPath(); ctx.roundRect(p.x - 45, p.y - 45, 90, 90, 6); ctx.fill(); ctx.stroke();
            ctx.fillStyle = (idx === (i % pins.length)) ? '{ACCENT}' : '{SECONDARY}';
            ctx.beginPath(); ctx.arc(p.x, p.y, 10, 0, Math.PI * 2); ctx.fill();
          }});

          drawStickman(cx - 220, gy - 207, {{ lookX: 1, lookY: -0.5, armL: [-20, 20], armR: [70, -60] }}, 1.35);
        }}
        """


def build_inside_out_body(cid, is_long, pal):
    """Generate drawing body for inside-out style (Layered architecture & internal conduits)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Inside Out: Layered cross-sections, blueprint lines and internal conduits
        ctx.strokeStyle = '{BORDER}33';
        ctx.lineWidth = 1.5;
        for (let x = 0; x < W; x += 60) {{
          ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke();
        }}
        for (let y = 0; y < H; y += 60) {{
          ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke();
        }}

        // Top Status HUD (Geometric Pips - Zero Text)
        ctx.fillStyle = '{SURFACE}'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.roundRect(cx - 240, 180, 480, 56, 28); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '{SECONDARY}';
        ctx.beginPath(); ctx.arc(cx - 190, 208, 9, 0, Math.PI * 2); ctx.fill();
        for (let p = 0; p < 8; p++) {{
          const px = cx - 120 + p * 32;
          ctx.fillStyle = (p === (i % 8)) ? '{ACCENT}' : '{BORDER}';
          ctx.beginPath(); ctx.arc(px, 208, (p === (i % 8)) ? 7 : 4, 0, Math.PI * 2); ctx.fill();
        }}

        // Center Stage Architectural Schematic (Zero Text)
        ctx.save();
        ctx.translate(cx, cy);

        // Outer chassis
        ctx.fillStyle = '{SURFACE}F2'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 4;
        ctx.beginPath(); ctx.roundRect(-380, -320, 760, 640, 24); ctx.fill(); ctx.stroke();

        // Multi-level cross sections
        const mode = i % 8;
        if (mode === 0) {{
          // Central Power Core with pulsing concentric conduits
          const r0 = 160 + Math.sin(t * 3) * 16;
          ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 8;
          ctx.beginPath(); ctx.arc(0, 0, r0, 0, Math.PI * 2); ctx.stroke();
          ctx.strokeStyle = '{HIGHLIGHT}'; ctx.lineWidth = 4;
          ctx.beginPath(); ctx.arc(0, 0, r0 - 40, 0, Math.PI * 2); ctx.stroke();
          ctx.fillStyle = '{SECONDARY}';
          ctx.beginPath(); ctx.arc(0, 0, 42 + Math.sin(t * 6) * 8, 0, Math.PI * 2); ctx.fill();
        }} else if (mode === 1) {{
          // Layered bus conduits with moving packet streams
          for (let b = -2; b <= 2; b++) {{
            ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 6;
            ctx.beginPath(); ctx.moveTo(-320, b * 90); ctx.lineTo(320, b * 90); ctx.stroke();
            const px = ((t * 260 + b * 110) % 640) - 320;
            ctx.fillStyle = (b % 2 === 0) ? '{ACCENT}' : '{SECONDARY}';
            ctx.beginPath(); ctx.arc(px, b * 90, 16, 0, Math.PI * 2); ctx.fill();
          }}
        }} else if (mode === 2) {{
          // Modular service grid with status beacons
          for (let gx = -1; gx <= 1; gx++) {{
            for (let gy = -1; gy <= 1; gy++) {{
              ctx.fillStyle = '#0F141C'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 2.5;
              ctx.beginPath(); ctx.roundRect(gx * 220 - 90, gy * 180 - 70, 180, 140, 12); ctx.fill(); ctx.stroke();
              ctx.fillStyle = (gx === 0 && gy === 0) ? '{HIGHLIGHT}' : '{ACCENT}';
              ctx.beginPath(); ctx.arc(gx * 220, gy * 180, 22, 0, Math.PI * 2); ctx.fill();
            }}
          }}
        }} else {{
          // High-throughput telemetry pipeline
          ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 10;
          ctx.beginPath();
          ctx.moveTo(-300, -180);
          ctx.bezierCurveTo(-100, -180, -100, 180, 100, 180);
          ctx.lineTo(300, 180);
          ctx.stroke();

          ctx.fillStyle = '{SECONDARY}';
          ctx.beginPath(); ctx.arc(0, 0, 50, 0, Math.PI * 2); ctx.fill();
        }}

        ctx.restore();
    """


def build_deep_dive_body(cid, is_long, pal):
    """Generate drawing body for deep-dive style (Sonar grid & telemetry inspection)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Deep Dive: Sonar grid, deep data telemetry and nested subsystem cards
        ctx.strokeStyle = '{BORDER}33';
        ctx.lineWidth = 1.5;
        for (let r = 80; r < W * 0.9; r += 90) {{
          ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.stroke();
        }}

        // Sonar sweeping arm
        const sweepA = t * 2.5;
        const sweepGrad = ctx.createRadialGradient(cx, cy, 20, cx, cy, 450);
        sweepGrad.addColorStop(0, '{ACCENT}44');
        sweepGrad.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = sweepGrad;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.arc(cx, cy, 450, sweepA - 0.4, sweepA);
        ctx.closePath();
        ctx.fill();

        // Top Status HUD (Geometric Pips - Zero Text)
        ctx.fillStyle = '{SURFACE}'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.roundRect(cx - 240, 180, 480, 56, 28); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '{ACCENT}';
        ctx.beginPath(); ctx.arc(cx - 190, 208, 9, 0, Math.PI * 2); ctx.fill();
        for (let p = 0; p < 8; p++) {{
          const px = cx - 120 + p * 32;
          ctx.fillStyle = (p === (i % 8)) ? '{ACCENT}' : '{BORDER}';
          ctx.beginPath(); ctx.arc(px, 208, (p === (i % 8)) ? 7 : 4, 0, Math.PI * 2); ctx.fill();
        }}

        // Center Stage Telemetry Card
        ctx.save();
        ctx.translate(cx, cy);
        ctx.fillStyle = '{SURFACE}F2'; ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(-380, -320, 760, 640, 20); ctx.fill(); ctx.stroke();

        // Target Reticle & Internal Subsystems
        ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.arc(0, 0, 220, 0, Math.PI * 2); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(-250, 0); ctx.lineTo(250, 0); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(0, -250); ctx.lineTo(0, 250); ctx.stroke();

        // Pulsing targets detected
        for (let tg = 0; tg < 3; tg++) {{
          const ta = tg * (Math.PI * 2 / 3) + t * 0.8;
          const tx = Math.cos(ta) * 140, ty = Math.sin(ta) * 140;
          ctx.fillStyle = (tg === 0) ? '{SECONDARY}' : '{HIGHLIGHT}';
          ctx.beginPath(); ctx.arc(tx, ty, 16 + Math.sin(t * 6 + tg) * 4, 0, Math.PI * 2); ctx.fill();
        }}

        ctx.restore();
    """


def build_paper_atlas_body(cid, is_long, pal):
    """Generate drawing body for paper-atlas style (Cut-paper layered card stock)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Paper Atlas: Cut-paper aesthetic with drop shadows and folding panels
        ctx.save();
        ctx.translate(cx, cy);

        // Layer 1: Base Card with Shadow
        ctx.fillStyle = 'rgba(0,0,0,0.45)';
        ctx.beginPath(); ctx.roundRect(-370, -310, 760, 640, 24); ctx.fill();
        ctx.fillStyle = '{SURFACE}';
        ctx.beginPath(); ctx.roundRect(-380, -320, 760, 640, 24); ctx.fill();

        // Layer 2: Tiered Paper Cutouts
        for (let l = 0; l < 3; l++) {{
          const ly = -180 + l * 160;
          ctx.fillStyle = 'rgba(0,0,0,0.3)';
          ctx.beginPath(); ctx.roundRect(-330, ly + 8, 660, 120, 16); ctx.fill();
          ctx.fillStyle = (l === (i % 3)) ? '{ACCENT}22' : '#0F141C';
          ctx.strokeStyle = (l === (i % 3)) ? '{ACCENT}' : '{BORDER}';
          ctx.lineWidth = 3;
          ctx.beginPath(); ctx.roundRect(-340, ly, 660, 120, 16); ctx.fill(); ctx.stroke();

          // Ribbon badge
          ctx.fillStyle = (l === 0) ? '{ACCENT}' : (l === 1 ? '{SECONDARY}' : '{HIGHLIGHT}');
          ctx.beginPath(); ctx.roundRect(-310, ly + 35, 50, 50, 12); ctx.fill();
        }}

        ctx.restore();
    """


def build_night_file_body(cid, is_long, pal):
    """Generate drawing body for night-file style (Declassified dossier HUD & registers)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Night File: Declassified dossier HUD, oscilloscope waveforms and registers
        ctx.save();
        ctx.translate(cx, cy);

        // Main dossier register card
        ctx.fillStyle = '{SURFACE}F6'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(-380, -320, 760, 640, 16); ctx.fill(); ctx.stroke();

        // Stamped classified badge (Zero Text - pure chevron graphic)
        ctx.fillStyle = '{SECONDARY}33'; ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(160, -290, 180, 54, 8); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '{SECONDARY}';
        ctx.beginPath(); ctx.arc(250, -263, 12, 0, Math.PI * 2); ctx.fill();

        // Oscilloscope waveform register
        ctx.fillStyle = '#0F141C'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.roundRect(-340, -180, 680, 220, 12); ctx.fill(); ctx.stroke();

        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 4; ctx.beginPath();
        for (let x = -320; x <= 320; x += 10) {{
          const wy = Math.sin((x + t * 240) * 0.04) * 60 * Math.sin(t * 3);
          if (x === -320) ctx.moveTo(x, -70 + wy); else ctx.lineTo(x, -70 + wy);
        }}
        ctx.stroke();

        // Redacted telemetry data blocks
        for (let r = 0; r < 4; r++) {{
          ctx.fillStyle = '{BORDER}';
          ctx.fillRect(-340 + r * 170, 90, 140, 24);
          ctx.fillStyle = '{CREAM}44';
          ctx.fillRect(-340 + r * 170, 130, 110, 14);
        }}

        ctx.restore();
    """


def build_tall_tale_body(cid, is_long, pal):
    """Generate drawing body for tall-tale style (Graphic novel dynamic panels)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Tall Tale: Bold graphic novel panels and high-contrast comic framing
        ctx.save();
        ctx.translate(cx, cy);

        // Angular graphic frame
        ctx.fillStyle = '{SURFACE}'; ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 6;
        ctx.beginPath();
        ctx.roundRect(-380, -320, 760, 640, 20);
        ctx.fill(); ctx.stroke();

        // Dynamic diagonal burst
        ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 4;
        ctx.beginPath(); ctx.moveTo(-380, -100); ctx.lineTo(380, -40); ctx.stroke();

        // Power gauge / Reactor core
        ctx.fillStyle = '#0F141C'; ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 5;
        ctx.beginPath(); ctx.arc(0, 80, 140, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

        // Pulsing hexagonal center
        ctx.fillStyle = '{HIGHLIGHT}';
        ctx.beginPath();
        for (let a = 0; a < 6; a++) {{
          const an = a * (Math.PI / 3) + t * 2;
          const hx = Math.cos(an) * 60, hy = 80 + Math.sin(an) * 60;
          if (a === 0) ctx.moveTo(hx, hy); else ctx.lineTo(hx, hy);
        }}
        ctx.closePath();
        ctx.fill();

        ctx.restore();
    """


def build_block_story_body(cid, is_long, pal):
    """Generate drawing body for block-story style (Isometric shifting voxel blocks)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    cube_sz = "52" if is_long else "44"
    return f"""
        // Block Story: Isometric shifting voxel cubes, architectural geometry
        ctx.save();
        ctx.translate(cx, cy);

        // Isometric projection helper
        function drawIsoCube(bx, by, size, topCol, leftCol, rightCol) {{
          const s = size;
          const h = s * 0.5;
          const w = s * 0.866;

          // Top face
          ctx.fillStyle = topCol;
          ctx.beginPath();
          ctx.moveTo(bx, by - s);
          ctx.lineTo(bx + w, by - h);
          ctx.lineTo(bx, by);
          ctx.lineTo(bx - w, by - h);
          ctx.closePath();
          ctx.fill();
          ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 1.5; ctx.stroke();

          // Left face
          ctx.fillStyle = leftCol;
          ctx.beginPath();
          ctx.moveTo(bx - w, by - h);
          ctx.lineTo(bx, by);
          ctx.lineTo(bx, by + s);
          ctx.lineTo(bx - w, by + h);
          ctx.closePath();
          ctx.fill();
          ctx.stroke();

          // Right face
          ctx.fillStyle = rightCol;
          ctx.beginPath();
          ctx.moveTo(bx + w, by - h);
          ctx.lineTo(bx, by);
          ctx.lineTo(bx, by + s);
          ctx.lineTo(bx + w, by + h);
          ctx.closePath();
          ctx.fill();
          ctx.stroke();
        }}

        // Central floating voxel grid
        const cols = 5;
        const rows = 4;
        const cubeSize = {cube_sz};

        for (let r = 0; r < rows; r++) {{
          for (let c = 0; c < cols; c++) {{
            const wave = Math.sin(t * 3.2 + c * 0.7 + r * 0.9) * 28;
            const isoX = (c - r) * (cubeSize * 0.866);
            const isoY = (c + r) * (cubeSize * 0.5) - 120 + wave;

            const isFocal = (c === 2 && r === 1);
            const topColor = isFocal ? '{ACCENT}' : (wave > 10 ? '{SURFACE}' : '#151921');
            const leftColor = isFocal ? '{ACCENT}CC' : '#0B0E14';
            const rightColor = isFocal ? '{SECONDARY}' : '#12161F';

            drawIsoCube(isoX, isoY, cubeSize, topColor, leftColor, rightColor);

            if (isFocal) {{
              // Pulsing beacon ring around focal block
              ctx.strokeStyle = '{ACCENT}';
              ctx.lineWidth = 3;
              ctx.beginPath();
              ctx.ellipse(isoX, isoY, cubeSize * 1.6, cubeSize * 0.8, 0, 0, Math.PI * 2);
              ctx.stroke();
            }}
          }}
        }}

        // Connecting telemetry links and architectural stress vectors
        ctx.strokeStyle = '{ACCENT}55'; ctx.lineWidth = 2; ctx.setLineDash([6, 6]);
        ctx.beginPath();
        ctx.moveTo(-280, 200); ctx.lineTo(0, -60); ctx.lineTo(280, 180);
        ctx.stroke();
        ctx.setLineDash([]);

        ctx.restore();
    """


def build_cutout_collage_body(cid, is_long, pal):
    """Generate drawing body for cutout-collage style (Vintage archival case file collage)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Cutout Collage: Archival case file collage, polaroid frames & pushpins
        ctx.save();
        ctx.translate(cx, cy);

        // Archival backdrop board with paper tape accents
        ctx.fillStyle = '{SURFACE}E6'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(-390, -330, 780, 660, 16); ctx.fill(); ctx.stroke();

        // 3 Layered archival polaroid cards (Zero Text)
        const cards = [
          {{ x: -160, y: -110, rot: -0.07, w: 260, h: 290, col: '{ACCENT}' }},
          {{ x: 150, y: -80, rot: 0.09, w: 280, h: 300, col: '{HIGHLIGHT}' }},
          {{ x: -20, y: 110, rot: -0.03, w: 320, h: 270, col: '{SECONDARY}' }},
        ];

        cards.forEach((cd, idx) => {{
          ctx.save();
          ctx.translate(cd.x, cd.y);
          ctx.rotate(cd.rot);

          // Card drop shadow
          ctx.fillStyle = 'rgba(0,0,0,0.4)';
          ctx.beginPath(); ctx.roundRect(-cd.w / 2 + 8, -cd.h / 2 + 8, cd.w, cd.h, 10); ctx.fill();

          // Polaroid paper body
          ctx.fillStyle = '#E8E1D3';
          ctx.beginPath(); ctx.roundRect(-cd.w / 2, -cd.h / 2, cd.w, cd.h, 10); ctx.fill();

          // Inner photo area with dark archival silhouette
          ctx.fillStyle = '#181C24';
          const pw = cd.w - 32;
          const ph = cd.h - 70;
          ctx.fillRect(-pw / 2, -cd.h / 2 + 16, pw, ph);

          // Abstract vector evidence graphic inside photo
          ctx.fillStyle = cd.col;
          ctx.beginPath();
          ctx.arc(0, -cd.h / 2 + 16 + ph * 0.45, 36, 0, Math.PI * 2);
          ctx.fill();
          ctx.fillStyle = '{CREAM}44';
          ctx.fillRect(-pw / 2 + 12, -cd.h / 2 + 16 + ph * 0.72, pw - 24, 10);

          // Brass pushpin at top
          ctx.fillStyle = '{SECONDARY}';
          ctx.beginPath(); ctx.arc(0, -cd.h / 2 + 10, 8, 0, Math.PI * 2); ctx.fill();
          ctx.strokeStyle = '#FFFFFF88'; ctx.lineWidth = 2; ctx.stroke();

          ctx.restore();
        }});

        // Red connection yarn lines between pushpins
        ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 3.5;
        ctx.beginPath();
        ctx.moveTo(cards[0].x, cards[0].y - 130);
        ctx.lineTo(cards[1].x, cards[1].y - 140);
        ctx.lineTo(cards[2].x, cards[2].y - 120);
        ctx.stroke();

        // Animated Magnifying Loupe sweeping across evidence
        const loupeX = Math.sin(t * 1.8) * 160;
        const loupeY = Math.cos(t * 1.5) * 90;
        ctx.save();
        ctx.translate(loupeX, loupeY);

        // Loupe glass rim
        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 6;
        ctx.beginPath(); ctx.arc(0, 0, 72, 0, Math.PI * 2); ctx.stroke();
        ctx.fillStyle = '{ACCENT}15'; ctx.fill();

        // Loupe handle
        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 9;
        ctx.beginPath(); ctx.moveTo(52, 52); ctx.lineTo(105, 105); ctx.stroke();

        // Crosshairs
        ctx.strokeStyle = '{ACCENT}88'; ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(-50, 0); ctx.lineTo(50, 0);
        ctx.moveTo(0, -50); ctx.lineTo(0, 50);
        ctx.stroke();

        ctx.restore();
        ctx.restore();
    """


def build_tier_pyramid_body(cid, is_long, pal):
    """Generate drawing body for tier-pyramid style (Stepped pyramid power hierarchy)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Tier Pyramid: Hierarchical stepped pyramid tiers and tactical radar sweep
        ctx.save();
        ctx.translate(cx, cy);

        // Frame container
        ctx.fillStyle = '{SURFACE}E0'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(-390, -330, 780, 660, 16); ctx.fill(); ctx.stroke();

        // 5 Stepped Pyramid Tiers
        const tiers = [
          {{ y: -240, h: 70, topW: 80, botW: 160, col: '{ACCENT}' }},
          {{ y: -160, h: 70, topW: 170, botW: 260, col: '{SECONDARY}' }},
          {{ y: -80, h: 70, topW: 270, botW: 370, col: '{HIGHLIGHT}' }},
          {{ y: 0, h: 70, topW: 380, botW: 490, col: '{CREAM}' }},
          {{ y: 80, h: 75, topW: 500, botW: 620, col: '{BORDER}' }},
        ];

        tiers.forEach((tr, idx) => {{
          const isScanning = (Math.floor((t * 2.5) % 5) === idx);
          ctx.fillStyle = isScanning ? tr.col + '44' : '#0F141C';
          ctx.strokeStyle = isScanning ? tr.col : '{BORDER}';
          ctx.lineWidth = isScanning ? 3.5 : 2;

          ctx.beginPath();
          ctx.moveTo(-tr.topW / 2, tr.y);
          ctx.lineTo(tr.topW / 2, tr.y);
          ctx.lineTo(tr.botW / 2, tr.y + tr.h);
          ctx.lineTo(-tr.botW / 2, tr.y + tr.h);
          ctx.closePath();
          ctx.fill(); ctx.stroke();

          // Tier indicator emblem (Zero Text)
          ctx.fillStyle = tr.col;
          ctx.beginPath();
          ctx.arc(0, tr.y + tr.h / 2, isScanning ? 12 : 8, 0, Math.PI * 2);
          ctx.fill();
        }});

        // Vertical scanning laser line
        const scanY = -240 + ((t * 180) % 395);
        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(-330, scanY); ctx.lineTo(330, scanY); ctx.stroke();
        ctx.fillStyle = '{ACCENT}33'; ctx.fillRect(-330, scanY - 6, 660, 12);

        // Radar circle in bottom corner
        ctx.strokeStyle = '{HIGHLIGHT}88'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(280, 220, 60, 0, Math.PI * 2); ctx.stroke();
        ctx.beginPath(); ctx.arc(280, 220, 30, 0, Math.PI * 2); ctx.stroke();
        // Radar sweep arm
        const sweepAngle = t * 4;
        ctx.strokeStyle = '{HIGHLIGHT}'; ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.moveTo(280, 220);
        ctx.lineTo(280 + Math.cos(sweepAngle) * 60, 220 + Math.sin(sweepAngle) * 60);
        ctx.stroke();

        ctx.restore();
    """


def build_one_take_body(cid, is_long, pal):
    """Generate drawing body for one-take style (Continuous kinetic tracking shot)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // One Take Flow: Continuous horizontal tracking shot along connected bezier pathway
        ctx.save();
        ctx.translate(cx, cy);

        // Horizon parallax lines
        ctx.strokeStyle = '{BORDER}44'; ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(-W / 2, -180); ctx.lineTo(W / 2, -180);
        ctx.moveTo(-W / 2, 220); ctx.lineTo(W / 2, 220);
        ctx.stroke();

        // Parallax background mountain / architectural silhouettes
        ctx.fillStyle = '{SURFACE}88';
        ctx.beginPath();
        ctx.moveTo(-W / 2, 220);
        for (let x = -W / 2; x <= W / 2; x += 60) {{
          const hy = 220 - Math.sin((x + t * 40) * 0.015) * 80 - 40;
          ctx.lineTo(x, hy);
        }}
        ctx.lineTo(W / 2, 220);
        ctx.closePath();
        ctx.fill();

        // Kinetic continuous bezier track
        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 5;
        ctx.beginPath();
        for (let x = -W / 2; x <= W / 2; x += 15) {{
          const by = Math.sin((x + t * 160) * 0.008) * 110 + Math.cos((x + t * 90) * 0.012) * 50;
          if (x === -W / 2) ctx.moveTo(x, by); else ctx.lineTo(x, by);
        }}
        ctx.stroke();

        // Tracking camera focus reticle following the path center
        const retY = Math.sin((t * 160) * 0.008) * 110 + Math.cos((t * 90) * 0.012) * 50;
        ctx.strokeStyle = '{HIGHLIGHT}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.arc(0, retY, 44, 0, Math.PI * 2); ctx.stroke();
        ctx.fillStyle = '{HIGHLIGHT}22'; ctx.fill();

        // Reticle target brackets
        ctx.strokeStyle = '{CREAM}'; ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.moveTo(-60, retY); ctx.lineTo(-44, retY);
        ctx.moveTo(60, retY); ctx.lineTo(44, retY);
        ctx.moveTo(0, retY - 60); ctx.lineTo(0, retY - 44);
        ctx.moveTo(0, retY + 60); ctx.lineTo(0, retY + 44);
        ctx.stroke();

        // Milestone nodes along the timeline (Zero Text)
        for (let m = -2; m <= 2; m++) {{
          const mx = m * 180 + ((t * 80) % 180) - 90;
          const my = Math.sin((mx + t * 160) * 0.008) * 110 + Math.cos((mx + t * 90) * 0.012) * 50;
          ctx.fillStyle = '{SECONDARY}';
          ctx.beginPath(); ctx.arc(mx, my, 12, 0, Math.PI * 2); ctx.fill();
          ctx.strokeStyle = '{CREAM}'; ctx.lineWidth = 2.5; ctx.stroke();
        }}

        ctx.restore();
    """


def build_body_cam_body(cid, is_long, pal):
    """Generate drawing body for body-cam style (Tactical HUD & flashlight perspective)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    beam_sz = "650" if is_long else "520"
    pad_x = "120" if is_long else "60"
    pad_y = "100" if is_long else "120"

    return f"""
        // Body Cam: Tactical HUD reticle, roving flashlight illumination & vignette
        ctx.save();

        // Roving handheld flashlight beam center
        const fx = cx + Math.sin(t * 1.8) * 75;
        const fy = cy + Math.cos(t * 2.2) * 50;

        // Flashlight radial illumination cone
        const beam = ctx.createRadialGradient(fx, fy, 40, fx, fy, {beam_sz});
        beam.addColorStop(0, 'rgba(255, 255, 230, 0.18)');
        beam.addColorStop(0.5, 'rgba(200, 220, 255, 0.06)');
        beam.addColorStop(1, 'rgba(0, 0, 0, 0.85)');
        ctx.fillStyle = beam;
        ctx.fillRect(0, 0, W, H);

        // Tactical Corner HUD Brackets
        const padX = {pad_x};
        const padY = {pad_y};
        const bLen = 60;
        ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 3;
        ctx.beginPath();
        // Top-left
        ctx.moveTo(padX, padY + bLen); ctx.lineTo(padX, padY); ctx.lineTo(padX + bLen, padY);
        // Top-right
        ctx.moveTo(W - padX - bLen, padY); ctx.lineTo(W - padX, padY); ctx.lineTo(W - padX, padY + bLen);
        // Bottom-left
        ctx.moveTo(padX, H - padY - bLen); ctx.lineTo(padX, padY); ctx.lineTo(padX + bLen, H - padY);
        // Bottom-right
        ctx.moveTo(W - padX - bLen, H - padY); ctx.lineTo(W - padX, H - padY); ctx.lineTo(W - padX, H - padY - bLen);
        ctx.stroke();

        // Central crosshair with tactical pitch ladder ticks
        ctx.save();
        ctx.translate(fx, fy);
        ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(0, 0, 36, 0, Math.PI * 2);
        ctx.moveTo(-50, 0); ctx.lineTo(-36, 0);
        ctx.moveTo(50, 0); ctx.lineTo(36, 0);
        ctx.moveTo(0, -50); ctx.lineTo(0, -36);
        ctx.moveTo(0, 50); ctx.lineTo(0, 36);
        ctx.stroke();

        // Blinking recording pip (Zero Text)
        const recBlink = Math.sin(t * 5) > 0;
        ctx.fillStyle = recBlink ? '#EF4444' : '#7F1D1D';
        ctx.beginPath(); ctx.arc(-240, -180, 10, 0, Math.PI * 2); ctx.fill();

        // Audio frequency telemetry waveform at bottom
        ctx.strokeStyle = '{SECONDARY}88'; ctx.lineWidth = 2.5;
        for (let b = 0; b < 16; b++) {{
          const bh = Math.abs(Math.sin(t * 8 + b * 0.6)) * 34 + 6;
          ctx.beginPath();
          ctx.moveTo(-120 + b * 16, 200);
          ctx.lineTo(-120 + b * 16, 200 - bh);
          ctx.stroke();
        }}

        ctx.restore();
        ctx.restore();
    """


def build_paint_dude_body(cid, is_long, pal):
    """Generate drawing body for paint-dude style (Digital whiteboard character with marker lines)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Paint Dude: Digital whiteboard illustration character, fluid marker curves
        ctx.save();
        ctx.translate(cx, cy);

        // Whiteboard grid canvas card
        ctx.fillStyle = '{SURFACE}F0'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(-390, -330, 780, 660, 20); ctx.fill(); ctx.stroke();

        // Subtle whiteboard grid dots
        ctx.fillStyle = '{BORDER}88';
        for (let gx = -350; gx <= 350; gx += 50) {{
          for (let gy = -290; gy <= 290; gy += 50) {{
            ctx.fillRect(gx, gy, 2, 2);
          }}
        }}

        // Dynamic Hand-drawn Marker Flowchart Nodes (Zero Text)
        // Card 1: Input node
        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 4;
        ctx.beginPath(); ctx.roundRect(-280, -220, 180, 110, 14); ctx.stroke();
        ctx.fillStyle = '{ACCENT}22'; ctx.fill();
        ctx.fillStyle = '{ACCENT}'; ctx.beginPath(); ctx.arc(-190, -165, 20, 0, Math.PI * 2); ctx.fill();

        // Flowchart arrow connecting Card 1 to Center Diamond
        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 3.5;
        ctx.beginPath();
        ctx.moveTo(-100, -165);
        ctx.bezierCurveTo(-40, -165, -40, -100, 20, -100);
        ctx.stroke();

        // Card 2: Decision Diamond
        ctx.fillStyle = '{HIGHLIGHT}22'; ctx.strokeStyle = '{HIGHLIGHT}'; ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.moveTo(80, -150); ctx.lineTo(150, -100); ctx.lineTo(80, -50); ctx.lineTo(10, -100);
        ctx.closePath();
        ctx.fill(); ctx.stroke();

        // Flowchart branches out of Diamond
        ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 3.5;
        ctx.beginPath();
        ctx.moveTo(150, -100); ctx.lineTo(260, -100); ctx.lineTo(260, 40);
        ctx.stroke();

        // Card 3: Execution Output Card
        ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 4;
        ctx.fillStyle = '{SECONDARY}22';
        ctx.beginPath(); ctx.roundRect(170, 40, 180, 110, 14); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '{SECONDARY}'; ctx.beginPath(); ctx.arc(260, 95, 20, 0, Math.PI * 2); ctx.fill();

        // Paint Dude character standing on the left presenting the board
        const charX = -220;
        const charY = 160;
        ctx.save();
        ctx.translate(charX, charY);

        // Body
        ctx.strokeStyle = '{CREAM}'; ctx.lineWidth = 5; ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(0, -60); ctx.lineTo(0, 40); // spine
        ctx.moveTo(0, 40); ctx.lineTo(-26, 120); // left leg
        ctx.moveTo(0, 40); ctx.lineTo(26, 120); // right leg
        ctx.stroke();

        // Head with glasses/visor
        ctx.fillStyle = '{SURFACE}'; ctx.strokeStyle = '{CREAM}'; ctx.lineWidth = 4;
        ctx.beginPath(); ctx.arc(0, -90, 30, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        // Cyan teacher visor / glasses
        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(-20, -96, 40, 12, 6); ctx.stroke();

        // Pointing Arm holding glowing marker wand
        const wandAngle = -0.6 + Math.sin(t * 3) * 0.15;
        ctx.strokeStyle = '{CREAM}'; ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.moveTo(0, -40); ctx.lineTo(40, -55);
        ctx.stroke();
        // Wand
        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 6;
        ctx.beginPath();
        ctx.moveTo(40, -55); ctx.lineTo(40 + Math.cos(wandAngle) * 90, -55 + Math.sin(wandAngle) * 90);
        ctx.stroke();
        // Glowing marker spark
        ctx.fillStyle = '{ACCENT}';
        ctx.beginPath();
        ctx.arc(40 + Math.cos(wandAngle) * 90, -55 + Math.sin(wandAngle) * 90, 8, 0, Math.PI * 2);
        ctx.fill();

        ctx.restore();
        ctx.restore();
    """


def build_bento_ui_body(cid, is_long, pal):
    """Generate drawing body for bento-ui style (Glassmorphic dark bento cards)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Bento UI: Glassmorphic dark bento grid cards, metric gauges and clean architecture
        ctx.save();
        ctx.translate(cx, cy);

        // Bento Card 1: Top-Left (Circular Progress Radial Donut)
        ctx.fillStyle = '{SURFACE}E8'; ctx.strokeStyle = '{ACCENT}66'; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.roundRect(-370, -290, 360, 260, 18); ctx.fill(); ctx.stroke();
        // Radial progress donut
        ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 14;
        ctx.beginPath(); ctx.arc(-190, -160, 60, 0, Math.PI * 2); ctx.stroke();
        const prog = ((t * 0.3) % 1) * Math.PI * 2;
        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 14; ctx.lineCap = 'round';
        ctx.beginPath(); ctx.arc(-190, -160, 60, -Math.PI / 2, -Math.PI / 2 + prog); ctx.stroke();
        ctx.lineCap = 'butt';

        // Bento Card 2: Top-Right (Modular Histogram Bar Chart)
        ctx.fillStyle = '{SURFACE}E8'; ctx.strokeStyle = '{HIGHLIGHT}66'; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.roundRect(10, -290, 360, 260, 18); ctx.fill(); ctx.stroke();
        // 5 Vertical histogram bars
        for (let b = 0; b < 5; b++) {{
          const bh = 40 + Math.abs(Math.sin(t * 3 + b * 0.8)) * 90;
          ctx.fillStyle = (b === 3) ? '{HIGHLIGHT}' : '{BORDER}';
          ctx.beginPath(); ctx.roundRect(50 + b * 60, -80 - bh, 36, bh, 8); ctx.fill();
        }}

        // Bento Card 3: Bottom-Left (Toggle Matrix & Status Beacons)
        ctx.fillStyle = '{SURFACE}E8'; ctx.strokeStyle = '{SECONDARY}66'; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.roundRect(-370, -10, 360, 280, 18); ctx.fill(); ctx.stroke();
        for (let r = 0; r < 3; r++) {{
          const ty = 30 + r * 75;
          ctx.fillStyle = '#0F141C'; ctx.beginPath(); ctx.roundRect(-340, ty, 300, 52, 10); ctx.fill();
          // Active toggle pill
          ctx.fillStyle = (r === 1) ? '{BORDER}' : '{SECONDARY}';
          ctx.beginPath(); ctx.roundRect(-90, ty + 12, 50, 28, 14); ctx.fill();
          ctx.fillStyle = '{CREAM}';
          const kx = (r === 1) ? -80 : -56;
          ctx.beginPath(); ctx.arc(kx, ty + 26, 10, 0, Math.PI * 2); ctx.fill();
        }}

        // Bento Card 4: Bottom-Right (Pipeline Node Architecture)
        ctx.fillStyle = '{SURFACE}E8'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.roundRect(10, -10, 360, 280, 18); ctx.fill(); ctx.stroke();
        // 3 Pipeline nodes connected
        const pnodes = [
          {{ x: 80, y: 130, c: '{ACCENT}' }},
          {{ x: 190, y: 70, c: '{HIGHLIGHT}' }},
          {{ x: 300, y: 130, c: '{SECONDARY}' }},
        ];
        ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(pnodes[0].x, pnodes[0].y); ctx.lineTo(pnodes[1].x, pnodes[1].y); ctx.lineTo(pnodes[2].x, pnodes[2].y);
        ctx.stroke();
        pnodes.forEach(pn => {{
          ctx.fillStyle = pn.c;
          ctx.beginPath(); ctx.arc(pn.x, pn.y, 22, 0, Math.PI * 2); ctx.fill();
          ctx.strokeStyle = '{CREAM}'; ctx.lineWidth = 3; ctx.stroke();
        }});

        ctx.restore();
    """


def build_primate_econ_body(cid, is_long, pal):
    """Generate drawing body for primate-econ style (Financial whiteboard & candlestick mechanics)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Primate Econ: Financial candlestick charts, compounding curves & flywheel loops
        ctx.save();
        ctx.translate(cx, cy);

        // Chart frame
        ctx.fillStyle = '{SURFACE}F2'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(-390, -330, 780, 660, 18); ctx.fill(); ctx.stroke();

        // Financial grid lines
        ctx.strokeStyle = '{BORDER}44'; ctx.lineWidth = 1.5;
        for (let y = -260; y <= 220; y += 60) {{
          ctx.beginPath(); ctx.moveTo(-360, y); ctx.lineTo(360, y); ctx.stroke();
        }}

        // Candlestick stock chart
        const candles = [
          {{ o: -20, c: -60, h: -80, l: -10 }},
          {{ o: -60, c: -40, h: -70, l: -30 }},
          {{ o: -40, c: -110, h: -130, l: -30 }},
          {{ o: -110, c: -90, h: -120, l: -80 }},
          {{ o: -90, c: -170, h: -190, l: -80 }},
          {{ o: -170, c: -150, h: -180, l: -140 }},
          {{ o: -150, c: -240, h: -260, l: -140 }},
        ];

        candles.forEach((cd, idx) => {{
          const kx = -300 + idx * 60;
          const isUp = cd.c < cd.o; // inverted y-axis
          const col = isUp ? '{SECONDARY}' : '#EF4444';

          // Wick
          ctx.strokeStyle = col; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.moveTo(kx, cd.h); ctx.lineTo(kx, cd.l); ctx.stroke();

          // Body
          ctx.fillStyle = col;
          const top = Math.min(cd.o, cd.c);
          const height = Math.max(Math.abs(cd.c - cd.o), 6);
          ctx.fillRect(kx - 14, top, 28, height);
        }});

        // Parabolic compound growth curve arcing upwards
        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 4;
        ctx.beginPath();
        for (let x = -320; x <= 320; x += 10) {{
          const normX = (x + 320) / 640;
          const curveY = 180 - Math.pow(normX, 2.5) * 420;
          if (x === -320) ctx.moveTo(x, curveY); else ctx.lineTo(x, curveY);
        }}
        ctx.stroke();

        // Pulsing compound particle moving along the curve
        const traceP = (t * 0.4) % 1;
        const traceX = -320 + traceP * 640;
        const traceY = 180 - Math.pow(traceP, 2.5) * 420;
        ctx.fillStyle = '{ACCENT}';
        ctx.beginPath(); ctx.arc(traceX, traceY, 10, 0, Math.PI * 2); ctx.fill();

        // Circular economic flywheel in bottom-right corner
        ctx.save();
        ctx.translate(220, 160);
        ctx.rotate(t * 1.5);
        ctx.strokeStyle = '{HIGHLIGHT}'; ctx.lineWidth = 4;
        ctx.beginPath(); ctx.arc(0, 0, 48, 0, Math.PI * 1.7); ctx.stroke();
        // Flywheel arrowhead
        ctx.fillStyle = '{HIGHLIGHT}';
        ctx.beginPath();
        ctx.moveTo(48, -8); ctx.lineTo(58, 8); ctx.lineTo(38, 8); ctx.closePath();
        ctx.fill();
        ctx.restore();

        ctx.restore();
    """


def build_hyper_frame_body(cid, is_long, pal):
    """Generate drawing body for hyper-frame style (3D perspective neon wireframe grid floor)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Hyper Frame: 3D perspective neon wireframe grid floor, floating HUD bounding cards
        ctx.save();
        ctx.translate(cx, cy);

        // Perspective Horizon
        const horizonY = -60;
        ctx.strokeStyle = '{HIGHLIGHT}'; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.moveTo(-W / 2, horizonY); ctx.lineTo(W / 2, horizonY); ctx.stroke();

        // Perspective converging floor grid lines
        ctx.strokeStyle = '{HIGHLIGHT}55'; ctx.lineWidth = 2;
        for (let gx = -W / 2; gx <= W / 2; gx += 70) {{
          ctx.beginPath();
          ctx.moveTo(0, horizonY);
          ctx.lineTo(gx * 2.2, H / 2);
          ctx.stroke();
        }}

        // Perspective horizontal grid rings spacing logarithmically
        for (let i = 1; i <= 9; i++) {{
          const hy = horizonY + Math.pow(i / 9, 2.2) * (H / 2 - horizonY);
          ctx.beginPath(); ctx.moveTo(-W / 2, hy); ctx.lineTo(W / 2, hy); ctx.stroke();
        }}

        // Floating Holographic 3D Wireframe Cube
        const rot = t * 1.4;
        const cubeR = 80;
        const cosR = Math.cos(rot), sinR = Math.sin(rot);

        ctx.save();
        ctx.translate(0, -160);
        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 3.5;
        // Draw 3D rotating isometric cube skeleton
        const pts = [
          {{ x: -cubeR * cosR, y: -cubeR * 0.5 + sinR * 20 }},
          {{ x: cubeR * cosR, y: -cubeR * 0.5 - sinR * 20 }},
          {{ x: cubeR * cosR, y: cubeR * 0.5 - sinR * 20 }},
          {{ x: -cubeR * cosR, y: cubeR * 0.5 + sinR * 20 }},
        ];
        ctx.beginPath();
        ctx.moveTo(pts[0].x, pts[0].y);
        ctx.lineTo(pts[1].x, pts[1].y);
        ctx.lineTo(pts[2].x, pts[2].y);
        ctx.lineTo(pts[3].x, pts[3].y);
        ctx.closePath();
        ctx.stroke();

        // Center glowing energy core
        ctx.fillStyle = '{ACCENT}';
        ctx.beginPath(); ctx.arc(0, 0, 16 + Math.sin(t * 8) * 4, 0, Math.PI * 2); ctx.fill();
        ctx.restore();

        // Floating HUD card overlays on left and right (Zero Text)
        ctx.fillStyle = '{SURFACE}CC'; ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.roundRect(-360, -280, 200, 130, 10); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '{ACCENT}'; ctx.fillRect(-340, -260, 60, 8);
        ctx.fillStyle = '{CREAM}44'; ctx.fillRect(-340, -240, 140, 6);

        ctx.strokeStyle = '{SECONDARY}';
        ctx.beginPath(); ctx.roundRect(160, -280, 200, 130, 10); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '{SECONDARY}'; ctx.fillRect(180, -260, 60, 8);
        ctx.fillStyle = '{CREAM}44'; ctx.fillRect(180, -240, 140, 6);

        ctx.restore();
    """


def build_manim_math_body(cid, is_long, pal):
    """Generate drawing body for manim-math style (3Blue1Brown slate backdrop & harmonic curves)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Manim Math: 3Blue1Brown slate backdrop, Cartesian axes, Fourier harmonic curves
        ctx.save();
        ctx.translate(cx, cy);

        // Slate background frame
        ctx.fillStyle = '#0D1117'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(-390, -330, 780, 660, 16); ctx.fill(); ctx.stroke();

        // Cartesian Grid
        ctx.strokeStyle = '{BORDER}44'; ctx.lineWidth = 1;
        for (let x = -340; x <= 340; x += 40) {{
          ctx.beginPath(); ctx.moveTo(x, -280); ctx.lineTo(x, 280); ctx.stroke();
        }}
        for (let y = -280; y <= 280; y += 40) {{
          ctx.beginPath(); ctx.moveTo(-340, y); ctx.lineTo(340, y); ctx.stroke();
        }}

        // Major X & Y Axes
        ctx.strokeStyle = '{CREAM}88'; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.moveTo(-350, 0); ctx.lineTo(350, 0); ctx.stroke(); // X
        ctx.beginPath(); ctx.moveTo(0, -290); ctx.lineTo(0, 290); ctx.stroke(); // Y
        // Axis tick marks
        for (let tk = -320; tk <= 320; tk += 80) {{
          if (tk === 0) continue;
          ctx.beginPath(); ctx.moveTo(tk, -6); ctx.lineTo(tk, 6); ctx.stroke();
          ctx.beginPath(); ctx.moveTo(-6, tk); ctx.lineTo(6, tk); ctx.stroke();
        }}

        // Parametric Harmonic Curve (Fourier combination: sin(x) + 0.5*sin(2x))
        ctx.strokeStyle = '{ACCENT}'; ctx.lineWidth = 4;
        ctx.beginPath();
        for (let x = -340; x <= 340; x += 5) {{
          const th = x * 0.02 + t * 2.5;
          const yVal = -(Math.sin(th) * 110 + Math.sin(th * 2.5) * 45);
          if (x === -340) ctx.moveTo(x, yVal); else ctx.lineTo(x, yVal);
        }}
        ctx.stroke();

        // Tangent vector indicator sliding along curve
        const curX = ((t * 90) % 600) - 300;
        const curTh = curX * 0.02 + t * 2.5;
        const curY = -(Math.sin(curTh) * 110 + Math.sin(curTh * 2.5) * 45);
        const slope = -(Math.cos(curTh) * 110 * 0.02 + Math.cos(curTh * 2.5) * 45 * 0.05);

        // Focal tangent point
        ctx.fillStyle = '{HIGHLIGHT}';
        ctx.beginPath(); ctx.arc(curX, curY, 8, 0, Math.PI * 2); ctx.fill();

        // Tangent arrow
        ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(curX - 40, curY - slope * 40);
        ctx.lineTo(curX + 40, curY + slope * 40);
        ctx.stroke();

        ctx.restore();
    """


def build_chat_drama_body(cid, is_long, pal):
    """Generate drawing body for chat-drama style (Sleek dark messaging dialogue bubbles)."""
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    return f"""
        // Chat Drama: Sleek dark messaging dialogue bubbles, typing indicator dots
        ctx.save();
        ctx.translate(cx, cy);

        // Chat phone / tablet frame
        ctx.fillStyle = '#10141D'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.roundRect(-370, -330, 740, 660, 24); ctx.fill(); ctx.stroke();

        // Top chat header bar (Zero Text)
        ctx.fillStyle = '{SURFACE}'; ctx.beginPath(); ctx.roundRect(-370, -330, 740, 70, [24, 24, 0, 0]); ctx.fill();
        ctx.fillStyle = '{ACCENT}'; ctx.beginPath(); ctx.arc(-310, -295, 18, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '{SECONDARY}'; ctx.beginPath(); ctx.arc(-296, -282, 6, 0, Math.PI * 2); ctx.fill(); // online pip
        ctx.fillStyle = '{CREAM}44'; ctx.fillRect(-270, -300, 120, 10);

        // Bubble 1: Incoming message (Left)
        ctx.fillStyle = '{SURFACE}'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.roundRect(-330, -220, 420, 90, 16); ctx.fill(); ctx.stroke();
        // Inner message wireframe lines
        ctx.fillStyle = '{CREAM}'; ctx.fillRect(-300, -195, 260, 8);
        ctx.fillStyle = '{CREAM}66'; ctx.fillRect(-300, -175, 180, 8);

        // Bubble 2: Outgoing message (Right)
        ctx.fillStyle = '{ACCENT}';
        ctx.beginPath(); ctx.roundRect(-70, -100, 400, 90, 16); ctx.fill();
        ctx.fillStyle = '#FFFFFF'; ctx.fillRect(-40, -75, 240, 8);
        ctx.fillStyle = '#FFFFFF88'; ctx.fillRect(-40, -55, 160, 8);
        // Double delivery ticks
        ctx.strokeStyle = '{SECONDARY}'; ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.moveTo(290, -45); ctx.lineTo(296, -39); ctx.lineTo(306, -51);
        ctx.moveTo(298, -45); ctx.lineTo(304, -39); ctx.lineTo(314, -51);
        ctx.stroke();

        // Bubble 3: Animated Typing Indicator Bubble (Left)
        ctx.fillStyle = '{SURFACE}'; ctx.strokeStyle = '{BORDER}'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.roundRect(-330, 20, 150, 60, 16); ctx.fill(); ctx.stroke();

        // 3 Jumping Typing Dots
        for (let d = 0; d < 3; d++) {{
          const dy = Math.sin(t * 7 + d * 0.9) * 8;
          ctx.fillStyle = '{ACCENT}';
          ctx.beginPath(); ctx.arc(-290 + d * 35, 50 + dy, 7, 0, Math.PI * 2); ctx.fill();
        }}

        ctx.restore();
    """


def build_block_story_3d_shots_js(cid, is_long, pal):
    """Generate native Three.js 3D Block-World Cinema Engine (@therealkai37 / @Gneef aesthetic) for src/shots.js."""
    is_bp = "backpage" in cid.lower()
    template = r'''// Auto-generated 3D Block-World Cinema visuals for Style: block-story (Channel: __CID__)
// Articulated R6 blocky 3D avatars, @Gneef outfits/props/HUDs, Dutch tilt, whip-slide cuts, & @therealkai37 16:9 mode.
import * as THREE from 'three';
import { ctx, W, H, clamp, lerp, seg, eo, circle } from './core/lib.js';
import { L, T } from './core/timing.js';
import { camera3D } from './core/engine3d.js';
import { BlockAvatar, createCompanions, buildAllWorlds, makeSignTexture } from './core/blockworld.js';

export function buildShots(E, script = null) {
  const S = [];
  const CUES = [];
  const add = (o) => (S.push(o), o);
  const cue = (t, type, o = {}) => CUES.push({ t: +t.toFixed(3), type, ...o });
  const cut = (i) => (i === 0 ? 0 : L(i) - 0.06);
  const blink = (t) => ((t % 3.1) < 0.11 ? 1 : 0);
  const getWordTalk = (t, lineIdx) => {
    const ws = T.words || [];
    let w = ws.find((x) => x.line === lineIdx && t >= x.s - 0.012 && t <= x.e + 0.012);
    if (!w) w = ws.find((x) => t >= x.s - 0.012 && t <= x.e + 0.012);
    if (!w) return 0;
    const dur = Math.max(0.05, w.e - w.s);
    const p = clamp((t - w.s) / dur, 0, 1);
    return Math.sin(p * Math.PI) * (0.55 + 0.45 * Math.abs(Math.sin(p * 2 * Math.PI)));
  };

  const isWide = W > H;
  const isBP = __IS_BP__;
  const worlds = buildAllWorlds();
  const companions = createCompanions();

  const cast = {
    leo: new BlockAvatar('leo'),
    maya: new BlockAvatar('maya'),
    sam: new BlockAvatar('sam'),
    owen: new BlockAvatar('owen'),
    grandma: new BlockAvatar('grandma'),
    kai_sim: new BlockAvatar('kai_sim'),
    zoe: new BlockAvatar('zoe'),
    principal: new BlockAvatar('principal'),
    shadow: new BlockAvatar('shadow'),
  };

  const castGroup = new THREE.Group();
  // Full native 16:9 widescreen world on Long-Form, 9:16 vertical on Shorts
  const cam = camera3D(isWide ? 44 : 50, W / H);

  // Pre-cache clean diegetic world signs (daylight clean cards for PromptLogic, warm mystery for BackPage)
  const signs = {
    no_run: makeSignTexture(['NO', 'RUNNING', '!EMERGENCIES', '!ONLY']),
    lies: makeSignTexture(['EVERY LIE', '!REVEALED'], { bg: '#FFFFFF', border: '#2563EB', fg: '#1E293B', accent: '#F59E0B' }),
    sound: makeSignTexture(['40 dB MAX', '!SILENT TOWN'], { bg: '#FEF2F2', border: '#EF4444', fg: '#111827', accent: '#EF4444' }),
    room9: makeSignTexture(['ROOM 9', '!EMPTY BY 3:00'], { bg: '#14532D', border: '#854D0E', fg: '#F8FAFC', accent: '#FACC15' }),
    past_due: makeSignTexture(['PAST DUE', '!MIDNIGHT RULE'], { bg: '#450A0A', border: '#EF4444', fg: '#FFFFFF', accent: '#FACC15' }),
    blink_cash: makeSignTexture(['+$100 / BLINK', '!PRICES SCALE'], { bg: '#FFFFFF', border: '#2563EB', fg: '#1E293B', accent: '#10B981' }),
    hours_buy: makeSignTexture(['BUY HOURS', '!TIME = CASH'], { bg: '#FFFFFF', border: '#10B981', fg: '#1E293B', accent: '#F59E0B' }),
    lie_cost: makeSignTexture(['1 LIE = -$1,000', '!SYSTEM ACTIVE'], { bg: '#FEF2F2', border: '#EF4444', fg: '#1E293B', accent: '#EF4444' }),
    iq_day: makeSignTexture(['24H TIMER', '!INFINITE IQ'], { bg: '#FEFCE8', border: '#F59E0B', fg: '#1E293B', accent: '#D97706' }),
    lab_alert: makeSignTexture(['SECURITY', '!ALERT LEVEL 5'], { bg: '#1E293B', border: '#EF4444', fg: '#F8FAFC', accent: '#F59E0B' }),
  };

  const drawOverlayParticles = (t, R, count = 24, col = 'rgba(255,255,255,0.28)') => {
    ctx.save();
    ctx.beginPath();
    ctx.rect(R.x, R.y, R.w, R.h);
    ctx.clip();
    for (let p = 0; p < count; p++) {
      const px = R.x + ((p * 89.7 + t * 55) % (R.w + 80)) - 40;
      const py = R.y + ((p * 131.3 - t * 38 + Math.sin(t * 1.8 + p) * 28) % (R.h + 80) + (R.h + 80)) % (R.h + 80) - 40;
      circle(px, py, 2.0 + (p % 3) * 1.4, col);
    }
    ctx.restore();
  };

  function detectChapterTheme(textBlob) {
    const b = textBlob.toLowerCase();
    if (/\b(one million steps|million steps|steps left|step one)\b/.test(b)) return 'steps';
    if (/\b(extra hours|buy.*hours|hours left|extra time)\b/.test(b)) return 'hours';
    if (/\b(hundred dollars|every blink|\+\$100|every single blink)\b/.test(b)) return 'blink';
    if (/\b(decibel|sound meter|silent town|40 db|forty decibels)\b/.test(b)) return 'sound';
    if (/\b(turns your skin.*blue|glowing blue|every single lie|bracelet.*lie|lie.*\$1,000)\b/.test(b)) return 'lies';
    if (/\b(classroom nine|room nine|empty by three)\b/.test(b)) return 'room9';
    if (/\b(past midnight|sleep.*illegal|clone neighborhood|three knocks)\b/.test(b)) return 'sleep';
    if (/\b(infinite iq|twenty-four hours)\b/.test(b)) return 'iq';
    if (/\b(secret value|floating hud|floating number|level)\b/.test(b)) return 'hud';
    return isBP ? 'town_rule' : 'cyber_rule';
  }

  function extractChapterTitle(rawText, fallbackIdx) {
    let s = String(rawText || '').trim();
    s = s.replace(/^(story\s+(?:one|two|three|four|five|six|seven|eight|nine|ten|\d+)|bonus(?:\s+simulation)?\s+story|next\s+story|story\s+finale\s+note)\s*[:\-—]*\s*/i, '');
    s = s.replace(/^in\s+this\s+(?:strange\s+|quiet\s+|neon\s+|bizarre\s+|chilly\s+|sleepy\s+|coastal\s+|simulated\s+|weird\s+|floating\s+)?(?:town|world|city|simulation|school|neighborhood|valley|village|sector\s+\w+),?\s*/i, '');
    s = s.replace(/^(?:what\s+if|everyone\s+only\s+gets|every\s+single|nobody\s+can)\s+/i, '');
    s = s.replace(/[^a-zA-Z0-9\s,'$+-]/g, ' ').replace(/\s+/g, ' ').trim();
    const words = s.split(/\s+/).filter(Boolean).slice(0, 4);
    if (!words.length) return `Story #${fallbackIdx + 1}`;
    return words.map((w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase()).join(' ');
  }

  function analyzeLine(lineTxt, i, total, theme, relIdx, relTotal, lineMeta = null) {
    const t = lineTxt.toLowerCase();
    const metaEmotion = String((lineMeta && (lineMeta.emotion || lineMeta.expr)) || '').toLowerCase();
    const metaSetting = String((lineMeta && lineMeta.setting) || '').toLowerCase();
    const metaSpeaker = String((lineMeta && lineMeta.speaker) || '').toLowerCase();

    // 1. Pick coherent world scene (PromptLogic uses bright colorful daylight lab_studio/town — never dark neon!)
    let worldKey = isBP ? 'town' : 'lab_studio';
    const isOutdoorMotion = /\b(traffic|sidewalk|street|road|zipline|zip-lines|wagon|wheelbarrow|dogs|fan|blink|billboard|pizza|bench)\b/.test(t);
    const isClassroom = /\b(classroom|chalkboard|homework|locker|algebra|blackboard|room nine|student desks|back row)\b/.test(t)
      || (/\b(school|teacher|exam|quiz)\b/.test(t) && !isOutdoorMotion && theme !== 'steps' && theme !== 'blink');
    if (metaSetting === 'classroom_warm') {
      worldKey = 'classroom';
    } else if (metaSetting === 'twilight_plaza') {
      worldKey = isBP ? 'night_town' : 'town';
    } else if (metaSetting === 'lab_studio') {
      worldKey = 'lab_studio';
    } else if (metaSetting === 'daylight_town' || metaSetting === 'park_path' || metaSetting === 'home_living' || metaSetting === 'bus_interior') {
      worldKey = 'town';
    } else if (/\b(grandma)\b/.test(t) && /\b(zip|wire|wires|pulley)\b/.test(t)) {
      worldKey = 'town';
    } else if (isClassroom) {
      worldKey = 'classroom';
    } else if ((/\b(midnight|two am|three am|knock|moon|clone|porch|past due|bedroom|asleep)\b/.test(t) || theme === 'sleep') && isBP) {
      worldKey = 'night_town';
    } else if (/\b(hospital|server|vault|security|backup|database|admin|blackout|wires|beacon)\b/.test(t) && isBP) {
      worldKey = 'facility';
    } else if (/\b(float|gravity|mirror|portal|clouds|hourglass|dream|void|unravel|string|strings|puppet)\b/.test(t) && isBP) {
      worldKey = 'sky_void';
    } else if (!isBP || /\b(blink|dollar|price|hud|billionaire|code|ai|chip|script|laptop|delete|xp|kiosk|hours)\b/.test(t)) {
      worldKey = 'lab_studio';
    }

    // 2. Pick main hero preset
    let heroKey = isBP ? 'leo' : 'kai_sim';
    if (metaSpeaker && metaSpeaker !== 'narrator') heroKey = metaSpeaker;
    else if (/\b(grandma)\b/.test(t)) heroKey = 'grandma';
    else if (/\b(maya|elena|clara|zoe|kira)\b/.test(t)) heroKey = /\b(zoe|kira)\b/.test(t) ? 'zoe' : 'maya';
    else if (/\b(sam|liam|noa|evan)\b/.test(t)) heroKey = 'sam';
    else if (/\b(owen|todd|mailman|pogo)\b/.test(t)) heroKey = 'owen';

    // 3. Pick buddy / adversary / companion
    let buddyKey = '';
    if (/\b(shadow|clone|twin)\b/.test(t)) buddyKey = 'shadow';
    else if (/\b(principal|boss|manager|mayor|teacher|billionaire)\b/.test(t)) buddyKey = 'principal';
    else if (/\b(friend|classmate|kids|everybody|everyone|neighbor|sister|push|wheelbarrow|wagon)\b/.test(t)) {
      buddyKey = heroKey === 'maya' ? 'sam' : 'maya';
    }

    let companion = '';
    if (/\b(dog|puppy|retriever|shiba|dogs)\b/.test(t)) companion = 'dog';
    else if (/\b(bee|bees|swarm)\b/.test(t)) companion = 'bees';
    else if (/\b(drone|ai|chip|server|robot|firewall|scanner)\b/.test(t) || (worldKey === 'lab_studio' && i % 3 === 1 && theme !== 'blink')) companion = 'drone';

    const skyStrings = /\b(string|strings|puppet|marionette|unravel|threads|control)\b/.test(t) || worldKey === 'sky_void';

    // 4. Pick action & facial mood
    const isDanger = /\b(alarm|siren|red alarm|red light|flashes? red|flashing red|turns? red|crimson|danger|trapped|slams|shut|crash|blackout|panic|zap|clang|vanish|sweat|furious|fire|sparks|flames)\b/.test(t);
    const isChase = /\b(sprint|run\b|running|race|racing|chase|flee|escape|dives|leap|hurr|stampede)\b/.test(t);
    const isWin = /\b(hero|gold|emerald|win|won|jackpot|crown|celebrat|cheering|vip|saved|portal|restored|sparkles|free|buys|shop|income|extra hours)\b/.test(t);
    const isStone = /\b(stone|freeze|frozen|statue)\b/.test(t) && /\b(statue|legs|zero|turn|solid|freeze|frozen)\b/.test(t);
    const isWheelbarrow = /\b(wheelbarrow|wagon|wagons|cart)\b/.test(t);
    const isBench = /\b(bench|park bench|sofa|couch|sat down)\b/.test(t) && worldKey !== 'classroom';
    const isHeart = /\b(love|heart|dream|obsessed|jackpot|diamond|delicious|pizza|shiny|bling|gold|cash)\b/.test(t) && !isDanger && !isStone;

    let anim = 'idle';
    let mood = 'curious';
    if (/\b(grandma)\b/.test(t) && /\b(zip|wire|pulley)\b/.test(t)) { anim = 'zipline'; mood = 'happy'; }
    else if (isWheelbarrow) { anim = 'wheelbarrow'; mood = 'happy'; }
    else if (/\b(pogo)\b/.test(t)) { anim = 'pogo'; mood = 'happy'; }
    else if (isStone || /\b(zap|glitch|blackout|knocked out)\b/.test(t)) { anim = isStone ? 'stone' : 'panic'; mood = isStone ? 'shock' : 'dizzy'; }
    else if (isChase) { anim = 'run'; mood = isDanger ? 'scared' : 'determined'; }
    else if (isDanger) { anim = 'panic'; mood = /\b(furious|yell|angry|manager)\b/.test(t) ? 'angry' : 'shock'; }
    else if (/\b(float|gravity|clouds|unravel)\b/.test(t)) { anim = 'float'; mood = 'shock'; }
    else if (isBench || (worldKey === 'classroom' && /\b(desk|sat|sit|algebra|quiz|class)\b/.test(t))) { anim = 'sit'; mood = 'curious'; }
    else if (isWin) { anim = 'celebrate'; mood = isHeart ? 'heart_eyes' : 'happy'; }
    else if (/\b(meanwhile|smartly|donates|kiosk|resets|nobody runs|billionaire|pretend)\b/.test(t)) {
      anim = i % 2 === 1 ? 'walk' : 'idle';
      mood = /\b(smartly|donates|resets|kiosk)\b/.test(t) ? 'smug' : 'deadpan';
    }
    else if (i % 3 === 1) { anim = 'walk'; mood = 'curious'; }

    const emotionToMood = {
      hook: 'curious',
      curious: 'curious',
      happy: 'happy',
      tense: 'determined',
      scared: 'scared',
      sad: 'sad',
      determined: 'determined',
      smug: 'smug',
      twist: 'shock',
      triumph: 'happy',
      warm: 'happy',
      neutral: 'neutral',
      panic: 'scared',
      win_hyped: 'happy',
      sarcastic_smug: 'smug',
      eerie_deadpan: 'deadpan',
    };
    if (emotionToMood[metaEmotion]) {
      mood = emotionToMood[metaEmotion];
    } else if (/\b(cry|crying|tear|terrified)\b/.test(t)) mood = 'crying';
    else if (isHeart && !isDanger && !isStone) mood = 'heart_eyes';
    else if (/\b(smugly|smirk|smirking)\b/.test(t)) mood = 'smug';
    else if (/\b(grin|laugh|smile|happy|celebrates)\b/.test(t) && !isDanger) mood = 'happy';
    else if (/\b(angry|yell|bark|furious)\b/.test(t)) mood = 'angry';
    else if (/\b(wait|how many|how fast|would you)\b/.test(t) && !isDanger && !isWin) mood = 'curious';

    // 5. Continuous Theme-Aware Chest Counter & Clean Overhead HUD
    let chestText = '';
    let chestDanger = false;
    if (theme === 'steps') {
      if (isStone || /\b(zero)\b/.test(t)) { chestText = '0'; chestDanger = true; }
      else if (/\b(nine|eight|three|two|step one)\b/.test(t)) { chestText = '2'; chestDanger = true; }
      else if (/\b(heroic|final.*step)\b/.test(t)) { chestText = '1'; chestDanger = true; }
      else if (relIdx <= 1) { chestText = '1,000,000'; }
      else if (isDanger || /\b(flashes red|running out)\b/.test(t)) { chestText = '9'; chestDanger = true; }
      else {
        const leftSteps = Math.max(300, 999850 - relIdx * 114200);
        chestText = leftSteps.toLocaleString('en-US');
      }
    } else if (theme === 'hours') {
      if (/\b(zero|expired|out of time)\b/.test(t)) { chestText = '00:00'; chestDanger = true; }
      else if (isDanger || /\b(countdown|seconds|running out)\b/.test(t)) { chestText = '00:03'; chestDanger = true; }
      else if (isWin || /\b(buy|extra|bonus)\b/.test(t)) { chestText = '+24 HRS'; }
      else { chestText = '12:00'; }
    } else if (theme === 'blink') {
      if (/\b(zero|donates|kiosk|resets)\b/.test(t)) { chestText = '$0'; }
      else if (/\b(one buck|plummet|buys|pizza shop)\b/.test(t)) { chestText = '$1 PRICE'; }
      else if (/\b(ten million|fifty thousand|furious)\b/.test(t)) { chestText = '$10M'; chestDanger = isDanger; }
      else { chestText = relIdx <= 1 ? '+$100' : '$' + String(100 * (relIdx + 1)); }
    } else if (theme === 'sound' && /\b(decibel|db|forty|fifty|clang|toast|loud|meter)\b/.test(t)) {
      chestText = isDanger ? '82 dB!' : '38 dB';
      chestDanger = isDanger;
    } else if (/\b(second|countdown|timer)\b/.test(t)) {
      chestText = '00:02';
      chestDanger = true;
    } else if (/\b(iq|five-hundred)\b/.test(t) || theme === 'iq') {
      chestText = 'IQ: 500';
    } else if (!isBP) {
      chestText = '$' + String(100 * (relIdx + 1));
    }

    let hudText = '';
    let hudColor = '#4FD1E8';
    if (/\b(error|unknown)\b/.test(t)) { hudText = 'ERROR: 0'; hudColor = '#FF4D5A'; }
    else if (/\b(infinite)\b/.test(t)) { hudText = 'VALUE: ∞'; hudColor = '#FACC15'; }
    else if (theme === 'hours') {
      hudText = isDanger ? 'TIME: LOW' : '+1 HR = $100';
      hudColor = isDanger ? '#FF4D5A' : '#34D399';
    } else if (theme === 'lies' && /\b(lie|lies|bracelet|zap|cost|thousand|wrist)\b/.test(t)) {
      hudText = isDanger ? '-$1,000' : '+$100';
      hudColor = isDanger ? '#FF4D5A' : '#34D399';
    } else if (theme === 'hud' && /\b(level|hud|luck|crown|value|million)\b/.test(t)) {
      hudText = 'LVL ' + (90 + (i % 10));
      hudColor = '#FACC15';
    } else if (theme === 'blink' && /\b(ten million|fifty thousand)\b/.test(t)) {
      hudText = isDanger ? 'PIZZA: $50K' : '+$100/BLINK';
      hudColor = isDanger ? '#FF4D5A' : '#34D399';
    }

    const lieGlow = false;

    // 6. Held Prop
    let prop = '';
    if (/\b(phone|screen|app|coach|run)\b/.test(t) && theme === 'iq') prop = 'phone';
    else if (/\b(dollar|cash|money|gold|coin|million|bank|buy|hours)\b/.test(t)) prop = 'money';
    else if (/\b(key)\b/.test(t)) prop = 'key';
    else if (/\b(screwdriver|wires|tool|backup)\b/.test(t)) prop = 'tool';
    else if (/\b(dark|flashlight|midnight|shadow)\b/.test(t)) prop = 'flashlight';

    // 7. World Signboard + Smart Visibility
    let signTex = signs.no_run;
    if (theme === 'room9' || worldKey === 'classroom') signTex = signs.room9;
    else if (worldKey === 'night_town') signTex = signs.past_due;
    else if (worldKey === 'facility') signTex = signs.lab_alert;
    else if (theme === 'lies') signTex = isBP ? signs.lies : signs.lie_cost;
    else if (theme === 'sound') signTex = signs.sound;
    else if (theme === 'iq') signTex = signs.iq_day;
    else if (theme === 'hours') signTex = signs.hours_buy;
    else if (theme === 'blink' || !isBP) signTex = signs.blink_cash;

    const closeup = /\b(face|eyes|stare|whisper|blink|tears|makeup|sweat|shock)\b/.test(t);
    const wantsSign = relIdx === 0 || /\b(sign|signs|warn|billboard|rule|past due|board|chalkboard)\b/.test(t);
    const showSign = ((relIdx === 0 && theme !== 'hud') || (wantsSign && !closeup && !isChase && anim !== 'zipline' && anim !== 'wheelbarrow')) && !hudText;
    const isCountdown = /\b(zero|nine|eight|three|two|step one|countdown|timer|seconds)\b/.test(t);
    const isClimax = isStone || isCountdown || /\b(wait|suddenly|exploded|slams|clang|zap|final)\b/.test(t);

    return {
      worldKey,
      heroKey,
      buddyKey,
      companion,
      skyStrings,
      isBench,
      anim,
      mood,
      chestText,
      chestDanger,
      hudText,
      hudColor,
      lieGlow,
      stone: isStone,
      prop,
      signTex,
      showSign,
      alarm: isDanger,
      isChase,
      isWin,
      isCountdown,
      isClimax,
      creepy: /\b(dark|shadow|chair|turn|whisper|clone|knock)\b/.test(t),
      curtainOpen: /\b(curtain|drape|portal|mirror)\b/.test(t),
      confetti: isWin,
      closeup,
    };
  }

  const total = T.lines.length;
  const chapterStarts = [0];
  for (let i = 1; i < total; i++) {
    const lt = ((T.lines[i] && T.lines[i].text) || '').toLowerCase();
    const isExplicit = /\b(story\s+(?:one|two|three|four|five|six|seven|eight|nine|ten|\d+)|bonus(?:\s+simulation)?\s+story|next\s+story)\b/.test(lt);
    const isStoryHook = i >= 3 && (i - chapterStarts[chapterStarts.length - 1] >= 3)
      && /^in\s+this\s+(?:strange\s+|quiet\s+|neon\s+|bizarre\s+|chilly\s+|sleepy\s+|coastal\s+|simulated\s+)?(?:town|world|city|school|neighborhood|valley|village)\b/.test(lt);
    if (isExplicit || isStoryHook) {
      chapterStarts.push(i);
    }
  }

  const chapterMeta = chapterStarts.map((startLine, chIdx) => ({
    num: chIdx + 1,
    title: extractChapterTitle((T.lines[startLine] && T.lines[startLine].text) || '', chIdx),
    startAt: cut(startLine),
  }));

  let storyChapter = 0;
  let shotIdx = 0;
  for (let i = 0; i < total; i++) {
    const stBase = cut(i);
    const endBase = i + 1 < total ? cut(i + 1) : T.dur;
    const lineDur = Math.max(0.4, endBase - stBase);

    const rawTxt = (T.lines[i] && T.lines[i].text) ? String(T.lines[i].text) : '';
    const lineTxt = rawTxt.toLowerCase();
    const isChapterStart = chapterStarts.includes(i) && i > 0;
    if (isChapterStart) storyChapter++;

    const chStart = chapterStarts[storyChapter] || 0;
    const chEnd = chapterStarts[storyChapter + 1] || total;
    const chText = T.lines.slice(chStart, chEnd).map((x) => (x && x.text) || '').join(' ');
    const theme = detectChapterTheme(chText);
    const baseDir = analyzeLine(
      lineTxt,
      i,
      total,
      theme,
      i - chStart,
      Math.max(1, chEnd - chStart),
      (script && script.lines && script.lines[i]) || T.lines[i] || null
    );
    const chapterInfo = chapterMeta[storyChapter] || { num: 1, title: 'STORY #1', startAt: 0 };

    // Snap micro-beats cleanly every ~2.0-2.8s when a line runs longer than 2.9s
    const subCount = lineDur > 2.9 ? Math.min(4, Math.max(2, Math.round(lineDur / 2.35))) : 1;
    const subDur = lineDur / subCount;

    for (let subIdx = 0; subIdx < subCount; subIdx++) {
      const st = stBase + subIdx * subDur;
      const myShotIdx = shotIdx++;
      const dir = {
        ...baseDir,
        mood: baseDir.mood,
        closeup: baseDir.closeup || (subCount > 1 && subIdx === subCount - 1),
      };
      const id = `S${String(myShotIdx + 1).padStart(2, '0')}`;

      // 0: push-in, 1: orbit, 2: OTS/chase, 3: closeup, 4: zipline, 5: low-angle dramatic
      let camMode = myShotIdx === 0 ? 0 : (myShotIdx % 5);
      if (dir.anim === 'zipline') camMode = 4;
      else if (dir.stone || (dir.skyStrings && myShotIdx % 2 === 1) || (dir.alarm && myShotIdx % 2 === 0)) camMode = 5;
      else if (dir.isChase || dir.anim === 'wheelbarrow') camMode = 2;
      else if (dir.closeup) camMode = 3;

      const useWhipSlide = myShotIdx > 0 && (isChapterStart || dir.isChase || dir.anim === 'wheelbarrow' || myShotIdx % 2 === 1);
      const slideSign = myShotIdx % 2 === 0 ? 1 : -1;

      add({
        id,
        at: st,
        chapter: chapterInfo,
        cam: [W / 2, Math.round(H * 0.45)],
        zoom: 0.04,
        note: `Shot ${myShotIdx + 1} (L${i + 1}.${subIdx + 1}) [${dir.worldKey}/${dir.heroKey}/${dir.anim}/${dir.mood}]`,
        draw(lt, d, t, blit, frameRect) {
          const R = frameRect || { x: 0, y: 0, w: W, h: H, isWide };
          const wObj = worlds[dir.worldKey] || worlds.town;
          const shotP = clamp(lt / Math.max(d, 0.2));

          // Update signboard cleanly
          if (wObj.signFaceMat && wObj.signFaceMat.map !== dir.signTex) {
            wObj.signFaceMat.map = dir.signTex;
            wObj.signFaceMat.needsUpdate = true;
          }
          if (wObj.signGroup) {
            wObj.signGroup.visible = !!dir.showSign;
            if (dir.worldKey === 'town') {
              wObj.signGroup.position.set(isWide ? 2.45 : 1.12, 0, isWide ? -3.8 : -4.6);
            } else if (dir.worldKey === 'night_town') {
              wObj.signGroup.position.set(isWide ? 2.25 : 1.05, 0, isWide ? -4.1 : -4.8);
            }
          }

          // Attach active cast & props cleanly
          castGroup.clear();
          const hero = cast[dir.heroKey] || cast.leo;
          castGroup.add(hero.group);

          let heroX = 0, heroY = 0, heroZ = 0.6;
          if (dir.anim === 'zipline') {
            heroX = lerp(-2.6, 2.6, shotP);
            heroY = 4.35;
            heroZ = -2.0;
            hero.group.rotation.y = heroX > 0 ? -0.3 : 0.3;
          } else if (dir.anim === 'wheelbarrow') {
            heroX = Math.sin(t * 2.2) * 0.16;
            heroZ = lerp(1.5, -2.0, shotP);
            hero.group.rotation.y = 0.32;
          } else if (dir.isChase) {
            heroX = Math.sin(t * 3.0) * 0.35;
            heroZ = lerp(2.0, -3.2, shotP);
            hero.group.rotation.y = Math.PI * (dir.worldKey === 'night_town' ? 0.85 : 0.15);
          } else if (dir.isBench) {
            heroX = 0.0;
            heroY = 0.05;
            heroZ = -0.8;
            hero.group.rotation.y = 0.22;
            castGroup.add(companions.bench);
            companions.bench.position.set(0, 0, -0.95);
            companions.bench.rotation.y = 0.22;
          } else if (dir.worldKey === 'classroom' && dir.anim === 'sit') {
            heroX = 0.0;
            heroY = 0.35;
            heroZ = -1.6;
            hero.group.rotation.y = 0.25;
          } else {
            heroX = dir.buddyKey ? (isWide ? -0.82 : -0.52) : (Math.sin(myShotIdx * 1.3) * (isWide ? 0.45 : 0.25));
            heroZ = 0.5;
            hero.group.rotation.y = (dir.buddyKey ? 0.32 : Math.sin(t * 0.8) * 0.22);
          }
          hero.group.position.set(heroX, heroY, heroZ);
          hero.setPose({
            anim: dir.anim,
            t,
            lt,
            mood: dir.mood,
            blink: blink(t),
            talk: getWordTalk(t, i),
            chestText: dir.chestText,
            chestDanger: dir.chestDanger,
            hudText: dir.hudText,
            hudColor: dir.hudColor,
            lieGlow: false,
            stone: dir.stone,
            prop: dir.prop,
          });

          // Secondary Buddy / Pusher / Principal / Shadow Twin
          if (dir.buddyKey && cast[dir.buddyKey]) {
            const b = cast[dir.buddyKey];
            castGroup.add(b.group);
            if (dir.anim === 'wheelbarrow') {
              // Buddy walks behind hero pushing the wheelbarrow handles
              b.group.position.set(heroX - 0.32, 0, heroZ - 1.15);
              b.group.rotation.y = hero.group.rotation.y;
              b.setPose({ anim: 'push', t: t + 0.2, lt, mood: 'happy', blink: blink(t + 1.1), talk: 0 });
            } else {
              const bx = dir.buddyKey === 'shadow' ? heroX + (isWide ? 1.25 : 0.95) : (heroX + (isWide ? 1.60 : 1.05));
              const bz = dir.buddyKey === 'shadow' ? heroZ - 1.35 + shotP * 0.5 : heroZ - 0.3;
              b.group.position.set(bx, 0, bz);
              b.group.rotation.y = dir.buddyKey === 'shadow' ? 0 : -0.38;
              b.setPose({
                anim: dir.buddyKey === 'shadow' ? (dir.isChase ? 'run' : 'walk') : (dir.alarm ? 'panic' : 'idle'),
                t: t + 0.4,
                lt,
                mood: dir.buddyKey === 'shadow' ? 'angry' : (dir.alarm ? 'shock' : (dir.isWin ? 'happy' : 'deadpan')),
                blink: blink(t + 1.3),
                talk: dir.buddyKey === 'principal' ? getWordTalk(t, i) * 0.6 : 0,
                lieGlow: false,
              });
            }
          }

          // Companions & Sky Strings
          if (dir.skyStrings && companions.sky_strings) {
            castGroup.add(companions.sky_strings);
            companions.sky_strings.position.set(heroX, heroY, heroZ);
            companions.sky_strings.update(t);
          }
          if (dir.companion === 'dog') {
            castGroup.add(companions.dog);
            companions.dog.position.set(heroX + (isWide ? 1.18 : 0.82), 0, heroZ + 0.3);
            companions.dog.rotation.y = -0.25;
            companions.dog.update(t);
          } else if (dir.companion === 'bees') {
            castGroup.add(companions.bees);
            companions.bees.position.set(heroX, 0.3, heroZ - 0.4);
            companions.bees.update(t);
          } else if (dir.companion === 'drone') {
            castGroup.add(companions.drone);
            companions.drone.scale.setScalar(isWide ? 0.82 : 0.68);
            companions.drone.position.set(heroX - (isWide ? 1.75 : 1.05), -0.35, heroZ - 1.1);
            companions.drone.update(t, dir.alarm);
          }

          wObj.scene.add(castGroup);
          wObj.anim(t, { alarm: dir.alarm, creepy: dir.creepy, curtainOpen: dir.curtainOpen });

          // Dynamic 3D Cinematography (Full 16:9 widescreen world on Long-Form, 9:16 tight framing on Shorts)
          const baseZ = isWide ? 5.65 : 6.35;
          let cx = heroX, cy = heroY + 1.55, cz = heroZ + baseZ;
          let lookX = heroX, lookY = heroY + (isWide ? 1.22 : 1.15), lookZ = heroZ;
          let tiltZ = 0;

          if (camMode === 0) {
            cx = lerp(isWide ? -1.15 : -0.65, isWide ? 0.65 : 0.35, eo(shotP));
            cy = heroY + lerp(2.15, 1.55, eo(shotP));
            cz = heroZ + lerp(baseZ + 1.2, baseZ - 0.15, eo(shotP));
          } else if (camMode === 2) {
            // Over-the-shoulder / side-tracking chase & wheelbarrow framing
            cx = heroX + (dir.anim === 'wheelbarrow' ? (isWide ? 2.1 : 1.55) : (isWide ? -1.45 : -1.12));
            cy = heroY + (dir.anim === 'wheelbarrow' ? 1.48 : 1.75);
            cz = heroZ + (dir.anim === 'wheelbarrow' ? (isWide ? 4.4 : 3.95) : (isWide ? 3.55 : 2.95));
            lookX = heroX + 0.12;
            lookY = heroY + 1.12;
            lookZ = heroZ - (dir.isChase ? 1.2 : 0.2);
          } else if (camMode === 3) {
            cx = heroX + (dir.alarm ? Math.sin(t * 28) * 0.05 : (isWide ? 0.35 : 0.22));
            cy = heroY + 1.62 + (dir.alarm ? Math.cos(t * 24) * 0.04 : 0);
            cz = heroZ + (isWide ? 3.35 : 3.95);
            lookY = heroY + 1.40;
          } else if (camMode === 4) {
            cx = 0.0;
            cy = 2.05;
            cz = heroZ + (isWide ? 5.85 : 6.9);
            lookX = heroX * 0.65;
            lookY = heroY + 0.65;
          } else if (camMode === 5) {
            // Dramatic Low-Angle shot (stone legs / alarm / sky strings)
            cx = heroX + (myShotIdx % 2 === 0 ? -0.75 : 0.75) * (isWide ? 1.4 : 1.0);
            cy = heroY + 0.75;
            cz = heroZ + (isWide ? 4.15 : 4.55);
            lookY = heroY + 1.42;
          } else {
            const ang = lerp(-0.24, 0.24, shotP) * (myShotIdx % 2 ? 1 : -1);
            const dist = baseZ - shotP * 0.35;
            cx = heroX + Math.sin(ang) * dist;
            cz = heroZ + Math.cos(ang) * dist;
            cy = heroY + 1.6 + Math.sin(t * 1.4) * 0.08;
          }

          // Real Dutch Tilt (~8-11 deg = 0.14-0.19 rad) on shock, stone, alarm & climax beats!
          if (dir.stone || dir.mood === 'shock' || dir.mood === 'scared' || dir.alarm || dir.isClimax) {
            const targetTilt = (myShotIdx % 2 === 0 ? 1 : -1) * ((dir.stone || dir.mood === 'shock') ? 0.175 : 0.145);
            tiltZ = lerp(0, targetTilt, eo(seg(lt, 0, 0.14)));
          }

          // Snappy 0.12s cut entry zoom-punch + micro-shake
          const cutP = seg(lt, 0, 0.12);
          const whipEase = eo(cutP);
          const punchZ = lt < 0.12 ? -0.52 * (1 - whipEase) : 0;
          const shakeX = lt < 0.12 && (dir.alarm || dir.stone || dir.mood === 'shock') ? Math.sin(lt * 96) * 0.045 * (1 - cutP) : 0;
          const shakeY = lt < 0.12 && (dir.alarm || dir.stone || dir.mood === 'shock') ? Math.cos(lt * 84) * 0.03 * (1 - cutP) : 0;

          cam.position.set(cx + shakeX, cy + shakeY, cz + punchZ);
          cam.lookAt(lookX, lookY, lookZ);
          if (tiltZ) cam.rotateZ(tiltZ);

          // Render WebGL 3D world cleanly onto #gl and blit with whip-slide / zoom-punch
          E.render(wObj.scene, cam, { exposure: dir.worldKey === 'night_town' ? 1.15 : 1.08 });
          const slideX = (lt < 0.12 && useWhipSlide) ? slideSign * (R.w * 0.18) * (1 - whipEase) : 0;
          const zoomScale = lt < 0.12 ? (1.0 + 0.09 * (1 - whipEase)) : 1.0;
          blit({ slideX, zoomScale });

          // Crisp 2D atmospheric finish inside active story frame (Zero neon, zero raw text on artwork!)
          if (dir.worldKey === 'night_town') {
            drawOverlayParticles(t, R, 18, 'rgba(244, 235, 217, 0.25)');
          } else if (dir.confetti) {
            ctx.save();
            ctx.beginPath();
            ctx.rect(R.x, R.y, R.w, R.h);
            ctx.clip();
            const cols = ['#FACC15', '#38BDF8', '#10B981', '#F472B6', '#EF4444'];
            for (let k = 0; k < 16; k++) {
              const px = R.x + ((k * 107 + t * 140) % (R.w + 40)) - 20;
              const py = R.y + ((k * 83 + t * 230) % (R.h + 40)) - 20;
              circle(px, py, 7 + (k % 3) * 2, cols[k % cols.length]);
            }
            ctx.restore();
          }

          if (dir.alarm) {
            ctx.save();
            ctx.beginPath();
            ctx.rect(R.x, R.y, R.w, R.h);
            ctx.clip();
            const pulse = (Math.sin(t * 11) * 0.5 + 0.5) * 0.18;
            const cxR = R.x + R.w / 2;
            const cyR = R.y + R.h / 2;
            const gr = ctx.createRadialGradient(cxR, cyR, R.w * 0.25, cxR, cyR, R.h * 0.70);
            gr.addColorStop(0, 'rgba(239, 68, 68, 0)');
            gr.addColorStop(1, `rgba(239, 68, 68, ${pulse.toFixed(3)})`);
            ctx.fillStyle = gr;
            ctx.fillRect(R.x, R.y, R.w, R.h);
            ctx.restore();
          }
        },
      });

      // Viral @therealkai37 / @Gneef Dynamic Audio SFX Choreography
      if (myShotIdx === 0 || (isChapterStart && subIdx === 0)) {
        cue(st, 'boom', { gain: 0.92 });
        cue(st + 0.04, 'whoosh', { gain: 0.72 });
      } else if (subIdx === 0 && (dir.stone || /\b(wait|suddenly|exploded|explodes|slams|clang|zap)\b/.test(lineTxt))) {
        cue(st, 'vineboom', { gain: 0.95 });
        if (/\b(zap|glitch|sprinkler|blackout|cyan)\b/.test(lineTxt)) cue(st + 0.12, 'glitch', { gain: 0.85 });
      } else if (dir.alarm && subIdx === 0) {
        cue(st, 'subdrop', { gain: 0.82 });
        cue(st + 0.16, 'alarm', { dur: 0.9, gain: 0.48 });
      } else if (dir.isWin && subIdx === 0) {
        cue(st, 'chime', { gain: 0.82 });
        cue(st + 0.14, 'sparkle', { dur: 0.85, gain: 0.65 });
      } else if (subIdx === 0 && (dir.chestText || dir.hudText)) {
        cue(st, 'pop', { gain: 0.76 });
      }

      // Subtle camera whip-whoosh on transitions + crisp countdown tick-tock layering
      if (myShotIdx > 0 && useWhipSlide) {
        cue(st, 'whoosh', { gain: 0.56 });
      }
      if (dir.isCountdown || dir.chestDanger) {
        const ticks = Math.min(5, Math.max(2, Math.floor(subDur / 0.42)));
        for (let k = 0; k < ticks; k++) {
          cue(st + 0.08 + k * 0.42, k % 2 === 0 ? 'tick' : 'tock', { gain: 0.65 });
        }
      }
    }
  }

  return { shots: S, cues: CUES };
}
'''
    return (
        template
        .replace("__CID__", cid)
        .replace("__IS_BP__", "true" if is_bp else "false")
    )


def generate_shots_js(channel_config, style="block-story", is_long=False):
    """Generate production-grade animated movie visuals for src/shots.js.

    Routes cleanly to each style's signature visual world while enforcing continuous
    living character kinematics, narration-matched story beats, slow background music cues,
    responsive 9:16 & 16:9 composition, and strict zero-text artwork:
    - 'block-story' (Default for Both Channels): True 3D Roblox-Style Block-World Cinema Engine (@therealkai37 / @Gneef aesthetic).
    - 'inside-out': Classic Flat 2D Explainer + Cyan X-Ray Cutaways + Continuous Motion.
    - 'primate-econ': Live Financial/Systems Candlesticks + Exponential Compounding Curves + Rotating Flywheel + Character & Drone Kinematics.
    - Other styles: Real Animated Movie Engine + signature graphic flourishes.
    """
    cid = channel_config["id"]
    pal = get_channel_palette(cid)
    if style == "block-story":
        return build_block_story_3d_shots_js(cid, is_long, pal)
    is_bp = "backpage" in cid.lower()

    shared_header = r'''// Auto-generated production animated movie visuals for Style: __STYLE__ (Channel: __CID__)
// Continuous Living Character Motion & Style-Signature Animation synchronized line-by-line
import { ctx, C, W, H, clamp, lerp, seg, eo, eio, eob, rnd, circle, ell, line, rr } from './core/lib.js';
import { L, Le, T } from './core/timing.js';
import * as K from './core/kit.js';

export function buildShots(E) {
  const S = [], CUES = [];
  const add = (o) => (S.push(o), o);
  const cue = (t, type, o = {}) => CUES.push({ t: +t.toFixed(3), type, ...o });
  const cut = (i) => (i === 0 ? 0 : L(i) - 0.08);
  const blink = (t) => ((t % 3.2) < 0.12 ? 1 : 0);

  const isWide = W > H;
  const BG = '__BG__';
  const SURFACE = '__SURFACE__';
  const BORDER = '__BORDER__';
  const ACCENT = '__ACCENT__';
  const CREAM = '__CREAM__';
  const SECONDARY = '__SECONDARY__';
  const HIGHLIGHT = '__HIGHLIGHT__';

  function detectNarrativeBeat(i, total, lineTxt) {
    if (i === total - 1 && total > 2) return 6; // Cinematic Letterbox Finale
    if (i === 0) return 0; // Establishing Scene

    // Order prioritizes exact crisis, sprint, tension, and breakthrough triggers without inflection gaps
    if (/\b(alarm|siren|klaxon|shriek|danger|catastroph|warning|meltdown|overload|explod|panic|slam|crash|collapse|mathematical trap|financial trap|fee)/.test(lineTxt)) {
      return 2; // Crisis / Danger Alert
    }
    if (/\b(sprint|run\b|running|race|racing|rush|leap|flee|escape|chase|hurr|dash|dive|diving|override|deploy)/.test(lineTxt)) {
      return 4; // High-Speed Action Sprint
    }
    if (/\b(trapped|strobe|sweat|realiz|dilemma|heart|ponder|stare|breath|dread|fear|shock|too slow|refus|human hands|ignore)/.test(lineTxt)) {
      return 3; // Psychological Close-Up
    }
    if (/\b(unlock|unseal|climax|revelation|golden light|emerald|triumph|breakthrough|seize|solv|stabiliz|surge|compound|autopilot|cyan light|won\b)/.test(lineTxt)) {
      return 5; // Breakthrough Climax
    }
    if (/\b(flashlight|torch|scan|search|investigat|corridor|step|walk|discover|prying|unroll|probe|wireframe|hologram|look|examin|ledger|dossier|pinpoint|xray|brain|body|stomach|chart|data)/.test(lineTxt)) {
      return 1; // Investigation / X-Ray / Data Scan
    }

    const cycle = [0, 1, 2, 3, 4, 5, 6];
    return cycle[i % cycle.length];
  }
'''

    if style == "inside-out":
        body = r'''
  const total = T.lines.length;
  for (let i = 0; i < total; i++) {
    const st = cut(i);
    const id = `S${String(i + 1).padStart(2, '0')}`;
    const lObj = T.lines[i];
    const rawTxt = lObj ? (typeof lObj === 'string' ? lObj : lObj.text || '') : '';
    const lineTxt = String(rawTxt).toLowerCase();
    const beat = detectNarrativeBeat(i, total, lineTxt);

    let cam = [W / 2 + Math.sin(i * 1.7) * (isWide ? 90 : 45), Math.round(H * 0.45) + Math.cos(i * 1.3) * 20];
    let zoom = 0.08 + (i % 3) * 0.04;
    if (beat === 1) { cam = [W / 2 + (i % 2 === 0 ? -70 : 70), Math.round(H * 0.46)]; zoom = 0.13; }
    else if (beat === 2) { cam = [W / 2 + Math.sin(i) * 40, Math.round(H * 0.43)]; zoom = 0.16; }
    else if (beat === 3) { cam = [W / 2, Math.round(H * 0.38)]; zoom = 0.18; }
    else if (beat === 4) { cam = [W / 2 + (i % 2 === 0 ? 80 : -80), Math.round(H * 0.45)]; zoom = 0.11; }
    else if (beat === 5) { cam = [W / 2, Math.round(H * 0.43)]; zoom = 0.13; }

    add({
      id,
      at: st,
      cam,
      zoom,
      note: `Inside Out Movie Shot ${i + 1} - Beat ${beat}`,
      draw(lt, d, t) {
        const cx = W / 2, cy = Math.round(H * 0.45);
        const manS = isWide ? 0.66 : 0.98;
        const manY = isWide ? Math.round(H * 0.46) : Math.round(H * 0.45);
        const wantsBrain = /\b(brain|mind|psycholog|memory|dream|cognit|think|neuron|illusi)\b/.test(lineTxt);
        const wantsHeart = /\b(heart|fear|panic|blood|stress|adrenalin|pulse)\b/.test(lineTxt);
        const xrMode = wantsHeart ? 'heart' : 'stomach';

        // Continuous cinematic dolly & subtle handheld movie drift inside every shot
        const shotP = clamp(lt / Math.max(d, 0.25));
        const dolly = 1.0 + shotP * 0.055;
        const driftX = Math.sin(t * 1.3 + i) * 14;
        const driftY = Math.cos(t * 1.1 + i) * 8;
        ctx.save();
        ctx.translate(cx + driftX, cy + driftY);
        ctx.scale(dolly, dolly);
        ctx.translate(-cx, -cy);

        if (beat === 0) {
          // ACT I: Bright flat vector room + hero walks smoothly in with living breathing
          K.room(t);
          const enterP = clamp(lt / (d * 0.55));
          const mx = lerp(cx - (isWide ? 360 : 280), cx, eo(enterP));
          const isMoving = enterP < 0.96;
          K.man({
            x: mx, y: manY, s: manS,
            dir: 1,
            walk: isMoving ? lt * 6.5 : null,
            breath: t * 3.0,
            look: Math.sin(t * 2.2) * 0.5,
            blink: blink(t),
            eyes: 'n',
            mouth: 'smile',
            arm: isMoving ? undefined : K.armPose(K.ARM.down, K.ARM.point, clamp((lt - d * 0.5) * 2)),
          });
          K.cinemaBars(eo(seg(lt, 0, 0.35)) * 0.85);
        } else if (beat === 1) {
          // ACT II: Signature X-Ray Anatomy Cutaway + Sweeping Cyan Scanline
          K.xray(t);
          const wx = lerp(cx - (isWide ? 240 : 180), cx + (isWide ? 40 : 20), eo(clamp(lt / (d * 0.75))));
          const pulse = Math.abs(Math.sin(t * 3.5));
          K.man({
            x: wx, y: manY, s: manS * 1.06,
            dir: 1,
            walk: lt * 5.2,
            xray: true,
            xrayHead: wantsBrain,
            xrayMode: xrMode,
            pulse,
            eyes: 'wide',
            mouth: 'o',
            brow: 0.7,
            blink: blink(t),
            look: 0.4,
            holding: (hx, hy) => K.magnifyingGlass(hx + 24, hy - 18, 0.85, -0.4 + Math.sin(t * 2.5) * 0.2),
          });
          // Pulsing diagnostic sonar ring over body/head
          const scanR = ((lt * 320) % 420);
          ctx.save();
          ctx.beginPath();
          ctx.arc(wx, wantsBrain ? (manY - 350 * manS) : manY, scanR, 0, Math.PI * 2);
          ctx.strokeStyle = `rgba(79, 209, 232, ${(1 - scanR / 420) * 0.55})`;
          ctx.lineWidth = 6;
          ctx.stroke();
          ctx.restore();
        } else if (beat === 2) {
          // ACT III: Sudden Danger Alert - Red Warning Triangles, ShockLines & Stumble
          K.xray(t);
          // Soft crimson alert vignette flash
          const flash = 0.14 + 0.10 * Math.abs(Math.sin(t * 7));
          ctx.fillStyle = `rgba(214, 40, 57, ${flash})`;
          ctx.fillRect(-300, -300, W + 600, H + 600);

          const stumble = Math.sin(t * 14) * 12;
          K.man({
            x: cx + stumble, y: manY, s: manS,
            dir: 1,
            lean: -12 + Math.sin(t * 8) * 3,
            eyes: 'wide',
            mouth: 'o',
            brow: 1,
            look: Math.sin(t * 8) * 0.6,
            arm: K.ARM.mouth,
            armL: K.ARM.wave,
          });
          K.shockLines(cx + stumble, manY - 350 * manS, 145 * manS, clamp(lt * 5));
          const wScale = eob(seg(lt, 0.1, 0.35)) * (isWide ? 0.85 : 1.0);
          K.warning(isWide ? cx + 440 : cx + 310, isWide ? 300 : 420, wScale);
          K.arrow(isWide ? cx - 420 : cx - 280, isWide ? 420 : 540, 220, 0.25 + Math.sin(t * 6) * 0.12, 0.9);
        } else if (beat === 3) {
          // ACT IV: Psychological Close-Up (Big Head + Stopwatch + Heartbeat + Sweat Drop)
          K.xray(t);
          const cuS = isWide ? 1.48 : 1.92;
          const cuY = isWide ? 940 : 1410;
          K.man({
            x: cx, y: cuY, s: cuS,
            dir: 1,
            breath: t * 4.5,
            xray: (i % 2 === 1),
            xrayHead: wantsBrain,
            xrayMode: xrMode,
            eyes: 'wide',
            mouth: 'flat',
            brow: 0.9,
            frown: true,
            look: Math.sin(t * 3.8) * 0.8,
            blink: blink(t),
          });
          // Rolling sweat bead on temple
          const headCenterY = cuY - 350 * cuS;
          const drip = (lt * 110) % 75;
          circle(cx + 68 * cuS, headCenterY - 40 + drip, 6, C.cyan);

          // Stopwatch ticking + beating heart flanking the hero
          const swX = isWide ? cx - 460 : 210, swY = isWide ? 440 : 460;
          K.stopwatch(swX, swY, isWide ? 0.45 : 0.42, t * 4.5);
          K.heart(isWide ? cx + 460 : W - 210, isWide ? 440 : 460, isWide ? 0.65 : 0.58, Math.abs(Math.sin(t * 6)));
          K.cinemaBars(1.0);
        } else if (beat === 4) {
          // ACT V: High-Speed Kinetic Sprint & RedX Obstacle Shatter
          K.room(t);
          const rx = lerp(W * 0.12, W * 0.88, clamp(lt / (d * 0.92)));
          K.man({
            x: rx, y: manY, s: manS,
            dir: 1,
            walk: lt * 14.5,
            lean: 16,
            eyes: 'n',
            mouth: 'flat',
            brow: 0.8,
            look: 0.8,
          });
          K.speedLines(rx - 90 * manS, manY - 120 * manS, 0.85);
          // Flashing red X obstacle left behind as hero sprints past
          const xAlpha = clamp(1.2 - lt / (d * 0.7));
          if (xAlpha > 0.05) {
            K.redX(cx + (isWide ? 360 : 240), cy, isWide ? 0.45 : 0.52, xAlpha * 0.85);
          }
        } else if (beat === 5) {
          // ACT VI: Monumental Breakthrough Climax (Organic Core Burst + Golden Rays)
          K.insideStomach(t, 0.85);
          // Expanding golden & cyan resonance waves
          for (let w = 0; w < 3; w++) {
            const rr0 = ((lt * 520 + w * 250) % 820);
            ctx.save();
            ctx.beginPath();
            ctx.arc(cx, cy, rr0, 0, Math.PI * 2);
            ctx.strokeStyle = `rgba(255, 212, 59, ${(1 - rr0 / 820) * 0.65})`;
            ctx.lineWidth = 10;
            ctx.stroke();
            ctx.restore();
          }
          K.burst(cx, cy - 60, 2.2 + Math.sin(t * 6) * 0.25, 0.95);
          K.man({
            x: cx, y: manY + 20, s: manS * 1.04,
            dir: 1,
            breath: t * 3.5,
            eyes: 'n',
            mouth: 'grin',
            look: 0,
            arm: K.armPose(K.ARM.down, K.ARM.wave, eo(clamp(lt / 0.5))),
            armL: K.armPose(K.ARM.down, K.ARM.wave, eo(clamp(lt / 0.5))),
          });
          K.cinemaBars(0.8);
        } else {
          // ACT VII: Cinematic Letterbox Finale & Direct-to-Camera Hook
          K.room(t);
          const turnP = eo(clamp(lt / 0.9));
          K.man({
            x: cx, y: manY, s: manS * 1.05,
            dir: 1,
            breath: t * 2.8,
            look: lerp(0.8, 0, turnP),
            blink: blink(t),
            eyes: 'n',
            mouth: 'smirk',
            smirk: true,
            arm: K.armPose(K.ARM.down, K.ARM.point, turnP),
            finger: Math.sin(t * 6) * 0.22,
          });
          K.cinemaBars(eo(seg(lt, 0, 0.4)));
        }
        ctx.restore();
      }
    });

    if (i === 0) {
      cue(st, 'subdrop', { gain: 0.9 });
      cue(st, 'whoosh', { gain: 0.8 });
    } else if (beat === 2) {
      cue(st, 'subdrop', { gain: 0.85 });
      cue(st, 'alarm', { dur: 1.4, gain: 0.6 });
    } else if (beat === 3) {
      cue(st, 'heartbeat', { gain: 0.85 });
      cue(st + 0.35, 'tick', { gain: 0.7 });
      cue(st + 0.85, 'tick', { gain: 0.7 });
    } else if (beat === 4) {
      cue(st, 'whoosh', { gain: 0.8 });
      cue(st + 0.25, 'riser', { dur: 1.0, gain: 0.65 });
    } else if (beat === 5) {
      cue(st, 'sparkle', { dur: 1.2, gain: 0.75 });
      cue(st, 'subdrop', { gain: 0.7 });
    } else if (beat === 1) {
      cue(st, 'whoosh', { gain: 0.7 });
      cue(st + 0.22, 'click', { gain: 0.75 });
    } else {
      cue(st, 'whoosh', { gain: 0.55 });
    }
  }

  return { shots: S, cues: CUES };
}
'''
    elif style == "primate-econ":
        body = r'''
  const GROUND = isWide ? Math.round(H * 0.83) : Math.round(H * 0.84);
  const FLOOR = isWide ? Math.round(H * 0.73) : Math.round(H * 0.74);
  const charH = isWide ? 540 : 780;

  // Primate Econ Visual Helpers (Zero-Text Procedural Financial & Compounding Mechanics)
  const drawCinemaLetterbox = (factor = 1.0) => {
    if (factor <= 0) return;
    const barH = Math.round((isWide ? 76 : 108) * factor);
    ctx.save();
    ctx.fillStyle = '#07090C';
    ctx.fillRect(0, 0, W, barH);
    ctx.fillRect(0, H - barH, W, barH);
    ctx.strokeStyle = '#06D6A055';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(0, barH); ctx.lineTo(W, barH);
    ctx.moveTo(0, H - barH); ctx.lineTo(W, H - barH);
    ctx.stroke();
    ctx.restore();
  };

  const drawEconGrid = (t, isCrash = false) => {
    const grad = ctx.createRadialGradient(W / 2, H * 0.4, 80, W / 2, H * 0.4, Math.max(W, H) * 0.75);
    grad.addColorStop(0, isCrash ? '#2B1018' : '#132043');
    grad.addColorStop(1, '#070B18');
    ctx.fillStyle = grad;
    ctx.fillRect(-300, -300, W + 600, H + 600);

    ctx.strokeStyle = isCrash ? 'rgba(239, 68, 68, 0.10)' : 'rgba(72, 202, 228, 0.09)';
    ctx.lineWidth = 1.5;
    const step = isWide ? 90 : 80;
    for (let x = 0; x <= W; x += step) {
      ctx.beginPath(); ctx.moveTo(x, -200); ctx.lineTo(x, H + 200); ctx.stroke();
    }
    for (let y = 0; y <= H; y += step) {
      ctx.beginPath(); ctx.moveTo(-200, y); ctx.lineTo(W + 200, y); ctx.stroke();
    }
    // Floating wealth/data bokeh motes
    for (let p = 0; p < 30; p++) {
      const px = ((p * 89.1 + t * 38) % (W + 120)) - 60;
      const py = ((p * 127.3 - t * 28 + Math.sin(t + p) * 25) % (H + 120) + H) % H;
      circle(px, py, 2 + (p % 3), isCrash ? 'rgba(239, 68, 68, 0.35)' : 'rgba(6, 214, 160, 0.32)');
    }
  };

  const drawEconChartBoard = (bx, by, bw, bh, lt, d, t, mode = 'growth') => {
    ctx.save();
    ctx.translate(bx, by);
    // Frosted dark card backing
    rr(-bw / 2, -bh / 2, bw, bh, 22);
    ctx.fillStyle = 'rgba(13, 21, 43, 0.86)';
    ctx.fill();
    ctx.strokeStyle = mode === 'crash' ? 'rgba(239, 68, 68, 0.65)' : 'rgba(72, 202, 228, 0.55)';
    ctx.lineWidth = 3;
    ctx.stroke();

    // Inner grid lines
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)';
    ctx.lineWidth = 1.5;
    for (let g = -2; g <= 2; g++) {
      const gy = (bh * 0.32) * (g / 2);
      ctx.beginPath(); ctx.moveTo(-bw * 0.44, gy); ctx.lineTo(bw * 0.44, gy); ctx.stroke();
    }

    // Animated Candlestick Bars
    const count = 8;
    const spanX = bw * 0.78;
    const p = clamp(lt / Math.max(d * 0.75, 0.4));
    for (let k = 0; k < count; k++) {
      const kx = -spanX / 2 + (k / (count - 1)) * spanX;
      const appear = clamp((p * count) - k + 0.4);
      if (appear <= 0) continue;

      const wobble = Math.sin(t * 4.5 + k * 0.9) * 8;
      let val0, val1, col;
      if (mode === 'crash') {
        const drop = (k / (count - 1)) * (bh * 0.46);
        val0 = -bh * 0.25 + drop * 0.8 + wobble;
        val1 = val0 + 48 * appear;
        col = k % 3 === 1 ? '#FFD166' : '#EF4444';
      } else {
        const rise = Math.pow((k + 0.5) / count, 1.65) * (bh * 0.56);
        val0 = bh * 0.30 - rise * 0.78 + wobble;
        val1 = val0 - (38 + k * 6) * appear;
        col = (k % 4 === 2 && mode !== 'breakthrough') ? '#EF4444' : '#06D6A0';
      }
      const wickHi = Math.min(val0, val1) - 18;
      const wickLo = Math.max(val0, val1) + 18;
      ctx.strokeStyle = col; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(kx, wickHi); ctx.lineTo(kx, wickLo); ctx.stroke();
      ctx.fillStyle = col;
      const topY = Math.min(val0, val1), hBar = Math.max(Math.abs(val1 - val0), 10);
      rr(kx - 14, topY, 28, hBar, 5);
      ctx.fill();
    }

    // Exponential Compounding Curve & Tracer Orb
    ctx.strokeStyle = mode === 'crash' ? '#EF4444' : '#FFD166';
    ctx.lineWidth = 5;
    ctx.beginPath();
    const steps = 28;
    for (let s = 0; s <= steps; s++) {
      const u = s / steps;
      if (u > p) break;
      const x = -spanX / 2 + u * spanX;
      const y = mode === 'crash'
        ? (-bh * 0.24 + Math.pow(u, 1.8) * (bh * 0.56))
        : (bh * 0.32 - Math.pow(u, 2.3) * (bh * 0.66));
      if (s === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    ctx.stroke();

    // Glowing comet orb leading the compounding curve
    const uOrb = p;
    const orbX = -spanX / 2 + uOrb * spanX;
    const orbY = mode === 'crash'
      ? (-bh * 0.24 + Math.pow(uOrb, 1.8) * (bh * 0.56))
      : (bh * 0.32 - Math.pow(uOrb, 2.3) * (bh * 0.66));
    circle(orbX, orbY, 13 + Math.sin(t * 8) * 3, mode === 'crash' ? '#EF4444' : '#FFD166');
    circle(orbX, orbY, 24, mode === 'crash' ? 'rgba(239,68,68,0.28)' : 'rgba(255,209,102,0.28)');
    ctx.restore();
  };

  const drawFlywheel = (fx, fy, rad, t, speedMult = 1.0, activeColor = '#48CAE4') => {
    ctx.save();
    ctx.translate(fx, fy);
    ctx.save();
    ctx.rotate(t * 1.4 * speedMult);
    ctx.strokeStyle = activeColor;
    ctx.lineWidth = 7;
    for (let arc = 0; arc < 3; arc++) {
      const a0 = arc * ((Math.PI * 2) / 3) + 0.15;
      ctx.beginPath(); ctx.arc(0, 0, rad, a0, a0 + 1.55); ctx.stroke();
    }
    for (let sp = 0; sp < 6; sp++) {
      const sa = sp * (Math.PI / 3);
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(Math.cos(sa) * rad * 0.85, Math.sin(sa) * rad * 0.85); ctx.stroke();
    }
    ctx.restore();
    circle(0, 0, rad * 0.28, '#06D6A0');
    circle(0, 0, rad * 0.14, '#FFFFFF');
    ctx.restore();
  };

  const total = T.lines.length;
  for (let i = 0; i < total; i++) {
    const st = cut(i);
    const id = `S${String(i + 1).padStart(2, '0')}`;
    const lObj = T.lines[i];
    const rawTxt = lObj ? (typeof lObj === 'string' ? lObj : lObj.text || '') : '';
    const lineTxt = String(rawTxt).toLowerCase();
    const beat = detectNarrativeBeat(i, total, lineTxt);

    let cam = [W / 2, Math.round(H * 0.46)];
    let zoom = 0.05;
    if (beat === 1) { cam = [Math.round(W * 0.48), Math.round(H * 0.47)]; zoom = 0.08; }
    else if (beat === 2) { cam = [W / 2, Math.round(H * 0.44)]; zoom = 0.11; }
    else if (beat === 3) { cam = [W / 2, Math.round(H * 0.41)]; zoom = 0.14; }
    else if (beat === 4) { cam = [W / 2, Math.round(H * 0.46)]; zoom = 0.08; }
    else if (beat === 5) { cam = [W / 2, Math.round(H * 0.45)]; zoom = 0.09; }

    add({
      id,
      at: st,
      cam,
      zoom,
      note: `Primate Econ Movie Shot ${i + 1} - Beat ${beat}`,
      draw(lt, d, t) {
        const cx = W / 2, cy = Math.round(H * 0.42);
        const isCrash = (beat === 2);
        drawEconGrid(t, isCrash);

        const robotY = GROUND - (isWide ? 360 : 500) + Math.sin(t * 5.0) * 18;
        const boardX = isWide ? cx + 380 : cx;
        const boardY = isWide ? cy - 20 : cy - 220;
        const boardW = isWide ? 680 : 820;
        const boardH = isWide ? 420 : 460;

        if (beat === 0) {
          // ACT I: Architect & Drone beside live compounding chart stage
          drawEconChartBoard(boardX, boardY, boardW, boardH, lt, d, t, 'growth');
          drawFlywheel(isWide ? cx - 560 : W - 180, isWide ? 240 : 280, isWide ? 82 : 76, t, 1.0, '#48CAE4');
          const enterP = clamp(lt / (d * 0.55));
          const charX = lerp(cx - (isWide ? 440 : 320), isWide ? cx - 260 : cx - 140, eo(enterP));
          K.person({
            x: charX,
            y: GROUND + (enterP < 0.96 ? Math.abs(Math.sin(lt * 6.5)) * 8 : Math.sin(t * 3.0) * 5),
            h: charH, dir: 1,
            walk: enterP < 0.96 ? lt * 6.5 : null,
            lean: enterP < 0.96 ? 8 : Math.sin(t * 2) * 2,
            mood: 'calm', look: [0.6, -0.3], blink: blink(t), glow: true
          });
          K.robotCompanion(charX + (isWide ? 180 : 280), robotY, 1.05, 'happy', t);
          drawCinemaLetterbox(0.95);
        } else if (beat === 1) {
          // ACT II: Telemetry Inspection & Rotating Holographic Flywheel + 3-Bucket Growth Stacks
          drawEconChartBoard(boardX, boardY, boardW, boardH, lt, d, t, 'growth');
          const fwX = isWide ? boardX - 240 : cx + 220;
          const fwY = isWide ? cy + 160 : FLOOR - 180;
          drawFlywheel(fwX, fwY, 72, t, 1.8, '#06D6A0');

          const wx = lerp(cx - 280, isWide ? cx - 220 : cx - 110, eo(clamp(lt / (d * 0.7))));
          K.person({
            x: wx, y: GROUND, h: charH, dir: 1,
            walk: lt * 5.2, mood: 'curious', look: [1, -0.2]
          });
          K.hologram(wx + 210, GROUND - 340, 1.0, null, t);
          K.robotCompanion(wx + 220, robotY - 50, 0.95, 'happy', t);
        } else if (beat === 2) {
          // ACT III: Financial Drain / Manual Trap / Market Crash Red Alert
          K.sirenAlert(t, '#EF4444');
          drawEconChartBoard(boardX, boardY, boardW, boardH, lt, d, t, 'crash');
          K.sparks(isWide ? cx + 260 : cx + 200, GROUND - 420, 22, t);

          const stumble = Math.sin(t * 12) * 10;
          K.person({
            x: (isWide ? cx - 240 : cx - 40) + stumble,
            y: GROUND, h: charH, dir: 1,
            lean: -14 + Math.sin(t * 6) * 4,
            mood: 'scared',
            arms: { L: [-45 + Math.sin(t * 10) * 16, 45], R: [-35 - Math.cos(t * 10) * 16, 45] },
            look: [Math.sin(t * 8) * 0.35, -0.4], blink: 0
          });
          K.robotCompanion(cx + (isWide ? 40 : 180), robotY + stumble, 1.05, 'scared', t);
        } else if (beat === 3) {
          // ACT IV: Psychological Close-Up (AR Cyber Visor + Rolling Sweat Drop + Dual Flanking Flywheels)
          const closeUpY = isWide ? 450 : 860;
          K.movieCloseUp(cx, closeUpY, isWide ? 165 : 240, {
            mood: 'worried', spotlight: true, look: [Math.sin(t * 3.5) * 0.38, 0]
          });
          // Clean translucent AR telemetry visor stripe over eyes
          const vw = isWide ? 156 : 228, vh = isWide ? 24 : 34;
          rr(cx - vw / 2, closeUpY - (isWide ? 32 : 46), vw, vh, 10);
          ctx.fillStyle = 'rgba(72, 202, 228, 0.25)'; ctx.fill();
          ctx.strokeStyle = 'rgba(72, 202, 228, 0.85)'; ctx.lineWidth = 2.5; ctx.stroke();
          // Glowing rolling sweat drop
          const drip = (lt * 125) % 80;
          circle(cx + (isWide ? 55 : 85), closeUpY - 45 + drip, 4.5, '#FFFFFF');
          // Flanking warning & gold flywheels drawn visible over spotlight
          drawFlywheel(isWide ? 260 : 190, isWide ? 440 : 520, isWide ? 82 : 76, t, 0.9, '#EF4444');
          drawFlywheel(isWide ? W - 260 : W - 190, isWide ? 440 : 520, isWide ? 82 : 76, -t, 0.9, '#FFD166');
          drawCinemaLetterbox(1.1);
        } else if (beat === 4) {
          // ACT V: High-Speed Sprint to Deploy Automated System
          K.speedLines(1, t);
          drawEconChartBoard(cx, isWide ? cy - 80 : cy - 260, boardW * 0.9, boardH * 0.85, lt, d, t, 'growth');
          const sprintX = lerp(W * 0.08, W * 0.90, clamp(lt / (d * 0.92)));
          const sprintCycle = lt * 14.5;
          K.person({
            x: sprintX, y: GROUND - Math.abs(Math.sin(sprintCycle)) * 20,
            h: charH, dir: 1, walk: sprintCycle, lean: 22, mood: 'determined',
            arms: { L: [45, 20], R: [-55, 65] }
          });
          K.sparks(sprintX - 40, GROUND - 130, 24, t);
          K.robotCompanion(sprintX - 150, robotY, 0.95, 'happy', t);
        } else if (beat === 5) {
          // ACT VI: Emerald Breakthrough & Compounding Flywheel Surge!
          drawEconChartBoard(boardX, boardY, boardW, boardH, lt, d, t, 'breakthrough');
          drawFlywheel(isWide ? cx - 480 : cx - 220, isWide ? cy - 20 : cy - 420, 95, t, 3.2, '#06D6A0');
          for (let w = 0; w < 4; w++) {
            const rr0 = ((lt * 560 + w * 240) % 860);
            circle(cx, FLOOR - 180, rr0, `rgba(6, 214, 160, ${(1 - rr0 / 860) * 0.32})`);
          }
          const armRaise = lerp(-20, 65, eo(clamp(lt / 0.7)));
          K.person({
            x: isWide ? cx - 240 : cx - 80, y: GROUND, h: charH, dir: 1,
            mood: 'happy', arms: { L: [armRaise, -40], R: [-armRaise * 0.4, 25] }, glow: true
          });
          K.robotCompanion(cx + (isWide ? -20 : 180), robotY - 40, 1.15, 'happy', t);
          drawCinemaLetterbox(0.85);
        } else {
          // ACT VII: Letterbox Resolution & Final Hook
          drawEconChartBoard(boardX, boardY, boardW * 0.92, boardH * 0.88, d, d, t, 'growth');
          const turnP = eo(clamp(lt / 1.0));
          K.person({
            x: isWide ? cx - 240 : cx - 60, y: GROUND + Math.sin(t * 2.8) * 4,
            h: charH, dir: 1, mood: 'calm', look: [lerp(0.8, 0, turnP), 0],
            blink: blink(t), glow: true
          });
          K.robotCompanion(cx + (isWide ? -10 : 170), robotY, 1.05, 'happy', t);
          drawCinemaLetterbox(eo(seg(lt, 0, 0.4)));
        }
      }
    });

    if (beat === 2) {
      cue(st, 'alarm', { dur: 1.4, gain: 0.65 });
      cue(st, 'thud');
    } else if (beat === 3) {
      cue(st, 'heartbeat');
      cue(st + 0.35, 'thud', { gain: 0.6 });
    } else if (beat === 4) {
      cue(st, 'whoosh', { gain: 0.75 });
      cue(st + 0.25, 'tock');
    } else if (beat === 5) {
      cue(st, 'sparkle', { dur: 1.2, gain: 0.7 });
      cue(st, 'whoosh');
    } else if (beat === 1) {
      cue(st, 'pop');
      cue(st + 0.3, 'tock');
    } else {
      cue(st, 'whoosh', { gain: 0.5 });
    }
  }

  return { shots: S, cues: CUES };
}
'''
    else:
        # Generic Animated Movie Engine with signature style flourishes
        body = r'''
  const GROUND = isWide ? Math.round(H * 0.82) : Math.round(H * 0.84);
  const FLOOR = isWide ? Math.round(H * 0.72) : Math.round(H * 0.74);
  const charH = isWide ? 580 : 820;

  const drawCinemaLetterbox = (factor = 1.0) => {
    if (factor <= 0) return;
    const barH = Math.round((isWide ? 84 : 115) * factor);
    ctx.save();
    ctx.fillStyle = '#07090C';
    ctx.fillRect(0, 0, W, barH);
    ctx.fillRect(0, H - barH, W, barH);
    ctx.strokeStyle = '__ACCENT__55';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(0, barH); ctx.lineTo(W, barH);
    ctx.moveTo(0, H - barH); ctx.lineTo(W, H - barH);
    ctx.stroke();
    ctx.restore();
  };

  const drawAtmosphereParticles = (t, count = 35, color = 'rgba(255, 230, 180, 0.28)') => {
    ctx.save();
    for (let p = 0; p < count; p++) {
      const px = ((p * 79.3 + t * 45) % (W + 200)) - 100;
      const py = ((p * 113.7 + Math.sin(t * 1.5 + p) * 40 + t * 20) % (H + 200)) - 100;
      const pr = 1.5 + ((p * 7) % 3.5);
      circle(px, py, pr, color);
    }
    ctx.restore();
  };

  const total = T.lines.length;
  for (let i = 0; i < total; i++) {
    const st = cut(i);
    const id = `S${String(i + 1).padStart(2, '0')}`;
    const lObj = T.lines[i];
    const rawTxt = lObj ? (typeof lObj === 'string' ? lObj : lObj.text || '') : '';
    const lineTxt = String(rawTxt).toLowerCase();
    const beat = detectNarrativeBeat(i, total, lineTxt);

    let cam = [W / 2 + Math.sin(i * 1.9) * (isWide ? 95 : 45), Math.round(H * 0.46) + Math.cos(i * 1.4) * 18];
    let zoom = 0.07 + (i % 3) * 0.04;
    if (beat === 1) { cam = [Math.round(W * 0.48) + (i % 2 === 0 ? -55 : 55), Math.round(H * 0.47)]; zoom = 0.11; }
    else if (beat === 2) { cam = [W / 2 + Math.sin(i) * 40, Math.round(H * 0.44)]; zoom = 0.14; }
    else if (beat === 3) { cam = [W / 2, Math.round(H * 0.41)]; zoom = 0.17; }
    else if (beat === 4) { cam = [Math.round(W * 0.5) + (i % 2 === 0 ? 70 : -70), Math.round(H * 0.46)]; zoom = 0.10; }
    else if (beat === 5) { cam = [W / 2, Math.round(H * 0.44)]; zoom = 0.11; }

    add({
      id,
      at: st,
      cam,
      zoom,
      note: `Shot ${i + 1} - Beat ${beat} (__STYLE__)`,
      draw(lt, d, t) {
        ctx.fillStyle = BG;
        ctx.fillRect(0, 0, W, H);
        const cx = W / 2, cy = Math.round(H * 0.44);
        const shotP = clamp(lt / Math.max(d, 0.25));
        const dolly = 1.0 + shotP * 0.05;
        const driftX = Math.sin(t * 1.4 + i) * 12;
        const driftY = Math.cos(t * 1.2 + i) * 7;
        ctx.save();
        ctx.translate(cx + driftX, cy + driftY);
        ctx.scale(dolly, dolly);
        ctx.translate(-cx, -cy);

        if (__IS_BP__) {
          let bgType = 'noir_city';
          if (/\b(ruin|ancient|rome|egypt|temple|pyramid)\b/.test(lineTxt)) bgType = 'ancient_ruins';
          else if (/\b(bunker|vault|tunnel|shaft|subterranean)\b/.test(lineTxt)) bgType = 'bunker';
          else if (/\b(office|desk|cabinet|dossier|record)\b/.test(lineTxt)) bgType = 'noir_office';
          else if (beat === 2 || beat === 4 || beat === 5) bgType = 'bunker';

          K.movieBackdrop(bgType, { night: true, t, alarm: (beat === 2 || beat === 4), wheelTurn: (beat === 5) });
          drawAtmosphereParticles(t, 40, 'rgba(180, 210, 240, 0.35)');

          if (beat === 0) {
            const enterP = clamp(lt / (d * 0.55));
            const charX = lerp(cx - 360, cx - 40, eo(enterP));
            const isMoving = enterP < 0.98;
            K.person({
              x: charX, y: GROUND + (isMoving ? Math.abs(Math.sin(lt * 6.5)) * 8 : Math.sin(t * 3.0) * 5),
              h: charH, cap: '#1C1C22', dir: 1, walk: isMoving ? lt * 6.5 : null,
              lean: isMoving ? 8 : Math.sin(t * 2) * 2, mood: 'calm', look: [isMoving ? 0.8 : 0.2, 0],
              blink: blink(t), glow: true
            });
          } else if (beat === 1) {
            const charX = lerp(cx - 300, cx + 50, eo(clamp(lt / (d * 0.85))));
            K.person({
              x: charX, y: GROUND - Math.abs(Math.sin(lt * 6.0)) * 10, h: charH, cap: '#1C1C22', dir: 1,
              walk: lt * 6.0, mood: 'curious', look: [1, 0],
              hold: (hx, hy) => K.flashlight(hx + 10, hy, 1.2, true, -0.06 + Math.sin(t * 2.5) * 0.12)
            });
          } else if (beat === 2) {
            K.sirenAlert(t, '#EF4444'); K.sparks(cx + 200, GROUND - 500, 28, t);
            const stumble = Math.sin(t * 12) * 10;
            K.person({
              x: cx - 40 + stumble, y: GROUND, h: charH, cap: '#1C1C22', dir: 1,
              lean: -16 + Math.sin(t * 6) * 4, mood: 'scared',
              arms: { L: [-50 + Math.sin(t * 10) * 18, 45], R: [-35 - Math.cos(t * 10) * 18, 50] },
              look: [Math.sin(t * 8) * 0.35, -0.4], blink: 0
            });
          } else if (beat === 3) {
            const closeUpY = isWide ? 440 : 860;
            K.movieCloseUp(cx, closeUpY, isWide ? 170 : 250, { mood: 'worried', spotlight: true, look: [Math.sin(t * 3.5) * 0.38, 0] });
            circle(cx + (isWide ? 45 : 70), closeUpY - 45 + ((lt * 130) % 80), 3.5, 'rgba(255,255,255,0.75)');
          } else if (beat === 4) {
            K.speedLines(1, t);
            const sprintX = lerp(W * 0.08, W * 0.92, clamp(lt / (d * 0.92)));
            K.person({
              x: sprintX, y: GROUND - Math.abs(Math.sin(lt * 15)) * 22, h: charH, cap: '#1C1C22',
              dir: 1, walk: lt * 15, lean: 24, mood: 'determined', arms: { L: [45, 20], R: [-55, 65] }
            });
            K.sparks(sprintX - 40, GROUND - 120, 30, t);
          } else if (beat === 5) {
            for (let w = 0; w < 4; w++) {
              const r = ((lt * 580 + w * 240) % 880);
              circle(cx, FLOOR - 180, r, 'rgba(242, 178, 62, ' + (1 - r / 880) * 0.42 + ')');
            }
            const armRaise = lerp(-20, 65, eo(clamp(lt / 0.8)));
            K.person({ x: cx - 40, y: GROUND, h: charH, cap: '#1C1C22', dir: 1, mood: 'happy', arms: { L: [armRaise, -40], R: [-armRaise * 0.4, 25] }, glow: true });
          } else {
            K.person({ x: cx, y: GROUND + Math.sin(t * 2.8) * 4, h: charH, cap: '#1C1C22', dir: 1, mood: 'calm', look: [lerp(0.8, 0, eo(clamp(lt / 1.1))), 0], blink: blink(t), glow: true });
          }
        } else if ('__STYLE__' === 'paint-dude') {
          // Viral Colorful Stickman Explainer World (bright pastel beats, expressive cartoon stickmen, animated props, zero dark/neon)
          const palBeats = [
            ['#DBEAFE', '#FEF3C7'], // 0: Sunny sky -> warm cream
            ['#D1FAE5', '#EFF6FF'], // 1: Fresh mint -> sky
            ['#FFE4E6', '#FEF3C7'], // 2: Coral alert -> amber
            ['#EDE9FE', '#DBEAFE'], // 3: Lavender -> sky close-up
            ['#CFFAFE', '#FEF9C3'], // 4: Kinetic cyan -> yellow
            ['#A7F3D0', '#FDE68A'], // 5: Emerald-gold payoff
            ['#E0F2FE', '#FEF3C7'], // 6: Warm daylight outro
          ];
          const bp = palBeats[beat] || palBeats[0];
          const bgGrad = ctx.createLinearGradient(0, 0, 0, H);
          bgGrad.addColorStop(0, bp[0]);
          bgGrad.addColorStop(1, bp[1]);
          ctx.fillStyle = bgGrad;
          ctx.fillRect(0, 0, W, H);

          // Soft sunlit clouds & warm sun
          const sunX = W * 0.86, sunY = H * 0.11;
          circle(sunX, sunY, isWide ? 58 : 44, '#FDE68A');
          circle(sunX, sunY, isWide ? 40 : 30, '#F59E0B');
          const cloudDrift = (t * 18) % (W + 240) - 120;
          ctx.fillStyle = 'rgba(255,255,255,0.75)';
          ell(cloudDrift, H * 0.13, 75, 28, 'rgba(255,255,255,0.75)');
          ell(cloudDrift + 45, H * 0.12, 55, 24, 'rgba(255,255,255,0.75)');

          // Clean pastel studio ground
          const groundCol = beat === 2 ? '#FECDD3' : (beat === 5 ? '#A7F3D0' : '#E2E8F0');
          ctx.fillStyle = groundCol;
          ctx.fillRect(0, GROUND, W, H - GROUND);
          ctx.fillStyle = '#1E293B';
          ctx.fillRect(0, GROUND, W, 5);

          // Helper: Expressive Colorful Cartoon Stickman (thick ink outline, colored shirt + cap, acting face)
          function drawColorfulStickman(sx, sy, opts = {}) {
            const h = opts.h || charH;
            const sc = h / 420;
            const dir = opts.dir || 1;
            const shirt = opts.shirt || '#2563EB';
            const capCol = opts.cap || '#F59E0B';
            const mood = opts.mood || 'happy';
            const walkPhase = opts.walk;
            const lean = opts.lean || 0;
            const blinkNow = opts.blink || 0;
            const look = opts.look || [0.3, -0.1];

            ctx.save();
            ctx.translate(sx, sy);
            ctx.scale(dir * sc, sc);
            ctx.rotate((lean * Math.PI) / 180);

            // Soft ground shadow
            ell(0, 4, 65, 14, 'rgba(15, 23, 42, 0.14)');

            const stride = walkPhase != null ? Math.sin(walkPhase) * 44 : 0;
            const liftL = walkPhase != null ? Math.max(0, Math.cos(walkPhase)) * 18 : 0;
            const liftR = walkPhase != null ? Math.max(0, -Math.cos(walkPhase)) * 18 : 0;

            // Legs (thick ink)
            ctx.strokeStyle = '#1E293B';
            ctx.lineWidth = 14;
            ctx.lineCap = 'round';
            ctx.lineJoin = 'round';
            ctx.beginPath();
            ctx.moveTo(-14, -145); ctx.lineTo(-22 - stride, -liftL);
            ctx.moveTo(14, -145); ctx.lineTo(22 + stride, -liftR);
            ctx.stroke();

            // Colorful shoes
            ell(-22 - stride + 8, -liftL - 4, 18, 9, capCol);
            ell(22 + stride + 8, -liftR - 4, 18, 9, capCol);

            // Arms
            const armWave = opts.wave ? Math.sin(t * 7) * 35 : 0;
            const armRaise = opts.raise ? -95 : 0;
            ctx.strokeStyle = '#1E293B';
            ctx.lineWidth = 13;
            ctx.beginPath();
            ctx.moveTo(-26, -245);
            ctx.lineTo(-65 - stride * 0.4, -175 + armRaise - armWave);
            ctx.moveTo(26, -245);
            ctx.lineTo(68 + stride * 0.4, -185 + armRaise + armWave);
            ctx.stroke();

            // Colorful Torso / Shirt with thick ink border
            ctx.fillStyle = shirt;
            ctx.strokeStyle = '#1E293B';
            ctx.lineWidth = 8;
            rr(-34, -265, 68, 125, 26);
            ctx.fill(); ctx.stroke();

            // White collar / pocket accent
            ctx.fillStyle = '#FFFFFF';
            rr(-14, -258, 28, 14, 6);
            ctx.fill();

            // Expressive Cartoon Head (warm white with thick ink outline)
            const headY = -325;
            const headR = 54;
            circle(0, headY, headR, '#FFFBEB');
            ctx.strokeStyle = '#1E293B';
            ctx.lineWidth = 8;
            ctx.beginPath(); ctx.arc(0, headY, headR, 0, Math.PI * 2); ctx.stroke();

            // Rosy cheeks
            circle(-28, headY + 14, 9, 'rgba(244, 63, 94, 0.28)');
            circle(28, headY + 14, 9, 'rgba(244, 63, 94, 0.28)');

            // Signature colorful cap
            ctx.fillStyle = capCol;
            ctx.strokeStyle = '#1E293B';
            ctx.lineWidth = 6;
            ctx.beginPath();
            ctx.arc(0, headY - 12, headR - 2, Math.PI, 0);
            ctx.closePath();
            ctx.fill(); ctx.stroke();
            rr(10, headY - 20, 56, 14, 7);
            ctx.fill(); ctx.stroke();

            // Eyes & Brows
            const eyeY = headY + 2;
            const lx = look[0] * 5, ly = look[1] * 4;
            if (blinkNow > 0.5) {
              ctx.strokeStyle = '#1E293B'; ctx.lineWidth = 5;
              ctx.beginPath();
              ctx.moveTo(-26, eyeY); ctx.lineTo(-10, eyeY);
              ctx.moveTo(10, eyeY); ctx.lineTo(26, eyeY);
              ctx.stroke();
            } else {
              circle(-18, eyeY, 10, '#FFFFFF');
              circle(18, eyeY, 10, '#FFFFFF');
              ctx.strokeStyle = '#1E293B'; ctx.lineWidth = 3.5;
              ctx.beginPath(); ctx.arc(-18, eyeY, 10, 0, Math.PI * 2); ctx.stroke();
              ctx.beginPath(); ctx.arc(18, eyeY, 10, 0, Math.PI * 2); ctx.stroke();
              circle(-18 + lx, eyeY + ly, 5, '#1E293B');
              circle(18 + lx, eyeY + ly, 5, '#1E293B');
            }

            // Mouth
            ctx.strokeStyle = '#1E293B'; ctx.lineWidth = 5;
            ctx.beginPath();
            if (mood === 'scared' || mood === 'worried') {
              ctx.arc(0, headY + 30, 11, 0, Math.PI * 2);
            } else if (mood === 'determined') {
              ctx.moveTo(-14, headY + 28); ctx.lineTo(14, headY + 24);
            } else {
              ctx.arc(0, headY + 20, 16, 0.15 * Math.PI, 0.85 * Math.PI);
            }
            ctx.stroke();
            ctx.restore();
          }

          // Upper visual prop stage (colorful animated icons/charts — zero static text!)
          const cardW = isWide ? 620 : 820;
          const cardH = isWide ? 360 : 440;
          const cardX = (isWide ? W * 0.62 : cx) - cardW / 2;
          const cardY = isWide ? 110 : 210;

          ctx.save();
          ctx.fillStyle = '#FFFFFF';
          ctx.strokeStyle = '#1E293B';
          ctx.lineWidth = 6;
          rr(cardX, cardY, cardW, cardH, 28);
          ctx.fill(); ctx.stroke();

          // Colorful window bar
          const headerCol = beat === 2 ? '#FECDD3' : (beat === 5 ? '#A7F3D0' : '#DBEAFE');
          ctx.fillStyle = headerCol;
          rr(cardX + 6, cardY + 6, cardW - 12, 46, [22, 22, 0, 0]);
          ctx.fill();
          circle(cardX + 36, cardY + 29, 9, '#EF4444');
          circle(cardX + 66, cardY + 29, 9, '#F59E0B');
          circle(cardX + 96, cardY + 29, 9, '#10B981');

          const innerX = cardX + 40;
          const innerY = cardY + 75;
          const innerW = cardW - 80;
          const innerH = cardH - 105;

          if (beat === 2) {
            // Trap / Loss beat: Red downward bars + warning triangle
            const barCols = ['#10B981', '#F59E0B', '#F97316', '#EF4444', '#DC2626'];
            for (let b = 0; b < 5; b++) {
              const bw = (innerW - 80) / 5;
              const bx = innerX + 10 + b * (bw + 16);
              const bh = Math.max(28, (innerH * 0.78) - b * (innerH * 0.13) + Math.sin(t * 5 + b) * 6);
              ctx.fillStyle = barCols[b];
              ctx.strokeStyle = '#1E293B'; ctx.lineWidth = 3;
              rr(bx, innerY + innerH - bh, bw, bh, 10);
              ctx.fill(); ctx.stroke();
            }
          } else if (beat === 5 || beat === 4) {
            // Growth / Compounding beat: Ascending rainbow bars + floating gold coins
            const barCols = ['#F59E0B', '#3B82F6', '#8B5CF6', '#EC4899', '#10B981'];
            for (let b = 0; b < 5; b++) {
              const bw = (innerW - 80) / 5;
              const bx = innerX + 10 + b * (bw + 16);
              const bh = (innerH * 0.22) + b * (innerH * 0.15) * (0.9 + 0.1 * Math.sin(t * 4 + b));
              ctx.fillStyle = barCols[b];
              ctx.strokeStyle = '#1E293B'; ctx.lineWidth = 3;
              rr(bx, innerY + innerH - bh, bw, bh, 10);
              ctx.fill(); ctx.stroke();
            }
            // Floating gold coins
            for (let c = 0; c < 4; c++) {
              const coinY = innerY + 35 + Math.sin(t * 4 + c * 1.4) * 14;
              const coinX = innerX + 70 + c * (innerW / 4.2);
              circle(coinX, coinY, 22, '#FBBF24');
              ctx.strokeStyle = '#1E293B'; ctx.lineWidth = 3;
              ctx.beginPath(); ctx.arc(coinX, coinY, 22, 0, Math.PI * 2); ctx.stroke();
              circle(coinX, coinY, 12, '#FEF08A');
            }
          } else {
            // Workflow / System beat: 3 colorful connected nodes + animated gear
            const nodeCols = [['#FEF3C7', '#F59E0B'], ['#DBEAFE', '#2563EB'], ['#D1FAE5', '#10B981']];
            const nw = (innerW - 70) / 3;
            for (let n = 0; n < 3; n++) {
              const nx = innerX + n * (nw + 35);
              const ny = innerY + innerH * 0.22;
              const nh = innerH * 0.56;
              ctx.fillStyle = nodeCols[n][0];
              ctx.strokeStyle = nodeCols[n][1];
              ctx.lineWidth = 5;
              rr(nx, ny, nw, nh, 18); ctx.fill(); ctx.stroke();
              const rPulse = 24 + (n === 1 ? Math.sin(t * 5) * 6 : 0);
              circle(nx + nw / 2, ny + nh / 2, rPulse, nodeCols[n][1]);
              if (n < 2) {
                ctx.strokeStyle = '#1E293B'; ctx.lineWidth = 5;
                ctx.beginPath();
                ctx.moveTo(nx + nw + 4, ny + nh / 2);
                ctx.lineTo(nx + nw + 31, ny + nh / 2);
                ctx.stroke();
              }
            }
          }
          ctx.restore();

          // Foreground Colorful Stickmen (with Beat 2 "Manual vs Autopilot" dual stickman contrast!)
          const heroX = isWide ? W * 0.18 : cx - 140;
          const buddyX = isWide ? W * 0.34 : cx + 170;

          if (beat === 2) {
            // Dual-stickman contrast: Coral Manual Stickman panicking vs Blue Autopilot Stickman calm
            const wobble = Math.sin(t * 11) * 8;
            drawColorfulStickman(heroX + wobble, GROUND, { h: charH, shirt: '#EF4444', cap: '#F59E0B', mood: 'scared', lean: -10, raise: true, blink: 0 });
            drawColorfulStickman(buddyX, GROUND, { h: charH * 0.94, shirt: '#10B981', cap: '#2563EB', dir: -1, mood: 'happy', blink: blink(t) });
          } else if (beat === 3) {
            // Big expressive cartoon close-up (bright lavender background, NO black screen!)
            drawColorfulStickman(isWide ? W * 0.24 : cx, GROUND + 110, { h: charH * 1.45, shirt: '#8B5CF6', cap: '#F59E0B', mood: 'worried', look: [Math.sin(t * 3) * 0.6, -0.2], blink: blink(t) });
          } else if (beat === 4) {
            const sprintX = lerp(W * 0.12, W * 0.82, clamp(lt / (d * 0.9)));
            drawColorfulStickman(sprintX, GROUND, { h: charH, shirt: '#2563EB', cap: '#10B981', walk: lt * 12, lean: 14, mood: 'determined', blink: blink(t) });
          } else if (beat === 5) {
            // Celebration confetti + waving stickman
            const confCols = ['#EF4444', '#F59E0B', '#10B981', '#2563EB', '#EC4899'];
            for (let k = 0; k < 14; k++) {
              const px = (W * 0.1) + ((k * 97 + t * 80) % (W * 0.8));
              const py = (H * 0.08) + ((k * 73 + t * 180) % (H * 0.65));
              circle(px, py, 8, confCols[k % confCols.length]);
            }
            drawColorfulStickman(isWide ? W * 0.22 : cx, GROUND, { h: charH * 1.05, shirt: '#10B981', cap: '#F59E0B', mood: 'happy', raise: true, wave: true, blink: blink(t) });
          } else {
            const enterP = clamp(lt / (d * 0.45));
            drawColorfulStickman(
              beat === 0 ? lerp(heroX - 160, heroX, eo(enterP)) : heroX,
              GROUND,
              {
                h: charH, shirt: '#2563EB', cap: '#F59E0B',
                walk: (beat === 0 && enterP < 0.95) ? lt * 6 : null,
                mood: 'happy', wave: (beat === 6), blink: blink(t)
              }
            );
            // Second friendly emerald stickman buddy on wide or intro/outro beats
            if (isWide || beat === 0 || beat === 6) {
              drawColorfulStickman(buddyX, GROUND, { h: charH * 0.92, shirt: '#10B981', cap: '#EC4899', dir: -1, mood: 'happy', blink: blink(t + 1.1) });
            }
          }
        } else {
          let scifiBg = (beat === 1 || beat === 4) ? 'server_vault' : 'cyber_deck';
          K.movieBackdrop(scifiBg, { night: true, t, alarm: (beat === 2 || beat === 4) });
          drawAtmosphereParticles(t, 35, 'rgba(88, 166, 255, 0.35)');
          const robotY = GROUND - 420 + Math.sin(t * 5.0) * 22;

          if (beat === 0) {
            const enterP = clamp(lt / (d * 0.55));
            K.person({ x: lerp(cx - 360, cx - 40, eo(enterP)), y: GROUND, h: charH, dir: 1, walk: enterP < 0.98 ? lt * 6.5 : null, mood: 'calm', look: [0.4, -0.2], blink: blink(t), glow: true });
            K.robotCompanion(cx + 170, robotY, 1.15, 'happy', t);
          } else if (beat === 1) {
            K.person({ x: lerp(cx - 260, cx - 40, eo(clamp(lt / (d * 0.75)))), y: GROUND, h: charH, dir: 1, walk: lt * 5.5, mood: 'curious', look: [1, 0] });
            K.hologram(cx + 180, GROUND - 340, 1.1, null, t);
            K.robotCompanion(cx + 180, robotY - 70, 0.95, 'happy', t);
          } else if (beat === 2) {
            K.sirenAlert(t, '#EF4444'); K.sparks(cx + 260, GROUND - 400, 26, t);
            const stumble = Math.sin(t * 12) * 10;
            K.person({ x: cx - 40 + stumble, y: GROUND, h: charH, dir: 1, lean: -14, mood: 'scared', look: [Math.sin(t * 8) * 0.35, -0.4], blink: 0 });
            K.robotCompanion(cx + 160, robotY + stumble, 1.1, 'scared', t);
          } else if (beat === 3) {
            const closeUpY = isWide ? 440 : 860;
            K.movieCloseUp(cx, closeUpY, isWide ? 170 : 250, { mood: 'worried', spotlight: true, look: [Math.sin(t * 3.5) * 0.38, 0] });
          } else if (beat === 4) {
            K.speedLines(1, t);
            const sprintX = lerp(W * 0.08, W * 0.92, clamp(lt / (d * 0.92)));
            K.person({ x: sprintX, y: GROUND - Math.abs(Math.sin(lt * 15)) * 22, h: charH, dir: 1, walk: lt * 15, lean: 22, mood: 'determined' });
            K.robotCompanion(sprintX - 140, robotY, 0.95, 'happy', t);
          } else if (beat === 5) {
            for (let w = 0; w < 4; w++) {
              const r = ((lt * 580 + w * 240) % 880);
              circle(cx, FLOOR - 180, r, 'rgba(52, 211, 153, ' + (1 - r / 880) * 0.42 + ')');
            }
            K.person({ x: cx - 40, y: GROUND, h: charH, dir: 1, mood: 'happy', glow: true });
            K.robotCompanion(cx + 170, robotY - 50, 1.2, 'happy', t);
          } else {
            K.person({ x: cx - 40, y: GROUND + Math.sin(t * 2.8) * 4, h: charH, dir: 1, mood: 'calm', look: [lerp(0.8, 0, eo(clamp(lt / 1.1))), 0], blink: blink(t), glow: true });
            K.robotCompanion(cx + 160, robotY, 1.05, 'happy', t);
          }
        }

        if (beat === 0 || beat === 6) drawCinemaLetterbox(1.0);
        else if (beat === 3) drawCinemaLetterbox(1.25);
        else if (beat === 5) drawCinemaLetterbox(0.85);
        else if (__IS_LONG__ && (i % 3 === 0)) drawCinemaLetterbox(0.95);
        ctx.restore();
      }
    });

    if (i === 0) {
      cue(st, 'subdrop', { gain: 0.85 });
      cue(st, 'whoosh', { gain: 0.8 });
    } else if (beat === 2) {
      cue(st, 'subdrop', { gain: 0.8 });
      cue(st + 0.15, 'alarm', { dur: 1.2, gain: 0.55 });
    } else if (beat === 3) {
      cue(st, 'tick', { gain: 0.75 });
      cue(st + 0.4, 'tick', { gain: 0.75 });
    } else if (beat === 4) {
      cue(st, 'whoosh', { gain: 0.85 });
      cue(st + 0.25, 'riser', { dur: 0.9, gain: 0.65 });
    } else if (beat === 5) {
      cue(st, 'chaching', { gain: 0.85 });
      cue(st + 0.15, 'sparkle', { dur: 1.0, gain: 0.65 });
    } else if (beat === 1) {
      cue(st, 'whoosh', { gain: 0.7 });
      cue(st + 0.22, 'click', { gain: 0.8 });
    } else {
      cue(st, 'whoosh', { gain: 0.6 });
    }
  }

  return { shots: S, cues: CUES };
}
'''

    code = (shared_header + body)
    code = code.replace("__STYLE__", style)
    code = code.replace("__CID__", cid)
    code = code.replace("__BG__", pal["BG"])
    code = code.replace("__SURFACE__", pal["SURFACE"])
    code = code.replace("__BORDER__", pal["BORDER"])
    code = code.replace("__ACCENT__", pal["ACCENT"])
    code = code.replace("__CREAM__", pal["CREAM"])
    code = code.replace("__SECONDARY__", pal["SECONDARY"])
    code = code.replace("__HIGHLIGHT__", pal["HIGHLIGHT"])
    code = code.replace("__IS_BP__", "true" if is_bp else "false")
    code = code.replace("__IS_LONG__", "true" if is_long else "false")
    return code
