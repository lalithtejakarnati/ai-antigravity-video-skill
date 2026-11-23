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
    else:  # promptlogic
        return {
            "BG": "#0D1117",           # GitHub Dark Dimmed BG
            "SURFACE": "#161B22",      # Tech Panel Surface
            "BORDER": "#30363D",       # Sleek Tech Border
            "ACCENT": "#58A6FF",       # Cyber Blue
            "CREAM": "#E6EDF3",        # Clean Monospace Light
            "SECONDARY": "#3FB950",    # Terminal Mint / Success Green
            "HIGHLIGHT": "#BC8CFF",    # Purple Synapse
            "MUTED": "#8B949E",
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


def generate_shots_js(channel_config, style="stick-story", is_long=False):
    """Generate full JavaScript source code for src/shots.js."""
    cid = channel_config["id"]
    pal = get_channel_palette(cid)

    BG = pal["BG"]
    SURFACE = pal["SURFACE"]
    BORDER = pal["BORDER"]
    ACCENT = pal["ACCENT"]
    CREAM = pal["CREAM"]
    SECONDARY = pal["SECONDARY"]
    HIGHLIGHT = pal["HIGHLIGHT"]

    # Select style body generator
    if style == "stick-story":
        draw_body = build_stick_story_body(cid, is_long, pal)
    elif style == "inside-out":
        draw_body = build_inside_out_body(cid, is_long, pal)
    elif style == "deep-dive":
        draw_body = build_deep_dive_body(cid, is_long, pal)
    elif style == "paper-atlas":
        draw_body = build_paper_atlas_body(cid, is_long, pal)
    elif style == "night-file":
        draw_body = build_night_file_body(cid, is_long, pal)
    elif style == "tall-tale":
        draw_body = build_tall_tale_body(cid, is_long, pal)
    else:
        draw_body = build_inside_out_body(cid, is_long, pal)

    cam_y = "Math.round(H * 0.44)" if is_long else "Math.round(H * 0.46)"
    zoom_val = "0.04" if is_long else "0.06"
    cy_val = "Math.round(H * 0.40)" if is_long else "H * 0.44"

    return f"""// Auto-generated production visuals for Style: {style} (Zero Text on Graphics)
import {{ ctx, C, W, H, clamp, lerp, seg, eo, eio, eob, rnd }} from './core/lib.js';
import {{ L, Le, T }} from './core/timing.js';

export function buildShots(E) {{
  const S = [], CUES = [];
  const add = (o) => (S.push(o), o);
  const cue = (t, type, o = {{}}) => CUES.push({{ t: +t.toFixed(3), type, ...o }});
  const cut = (i) => (i === 0 ? 0 : L(i) - 0.08);

  const BG = '{BG}';
  const SURFACE = '{SURFACE}';
  const BORDER = '{BORDER}';
  const ACCENT = '{ACCENT}';
  const CREAM = '{CREAM}';
  const SECONDARY = '{SECONDARY}';
  const HIGHLIGHT = '{HIGHLIGHT}';

  for (let i = 0; i < T.lines.length; i++) {{
    const st = cut(i);
    const id = `S${{String(i + 1).padStart(2, '0')}}`;

    add({{
      id,
      at: st,
      cam: [W / 2, {cam_y}],
      zoom: {zoom_val},
      note: `Shot ${{i + 1}} - {style}`,
      draw(lt, d, t, blit) {{
        const p = clamp(lt / d);
        ctx.fillStyle = BG;
        ctx.fillRect(0, 0, W, H);

        const cx = W / 2, cy = {cy_val};

{draw_body}
      }}
    }});

    const sfx = (i % 4 === 0) ? 'whoosh' : ((i % 4 === 1) ? 'pop' : ((i % 4 === 2) ? 'slide' : 'thud'));
    cue(st, sfx, {{ gain: 0.5 }});
  }}

  return {{ shots: S, cues: CUES }};
}}
"""
