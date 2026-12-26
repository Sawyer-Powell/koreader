-- Minimal headless crengine render/benchmark harness for KOReader.
--
-- Runs inside an installed KOReader emulator tree (uses KOReader's
-- libkoreader-cre, font set, hyphenation dictionaries, data/epub.css and
-- ffi/blitbuffer PNG writer), without opening any window or SDL surface.
--
-- Usage (normally via render.sh):
--   ./luajit /path/to/render.lua --mode 0 --out DIR --pages 12,13,14

require("setupkoenv")

local ffi = require("ffi")
local Blitbuffer = require("ffi/blitbuffer")
local cre = require("libs/libkoreader-cre")

pcall(ffi.cdef, [[
typedef long time_t;
struct timespec { time_t tv_sec; long tv_nsec; };
int clock_gettime(int clk_id, struct timespec *tp);
int setenv(const char *name, const char *value, int overwrite);
]])
local CLOCK_MONOTONIC = 1
local function now_ms()
    local ts = ffi.new("struct timespec")
    if ffi.C.clock_gettime(CLOCK_MONOTONIC, ts) == 0 then
        return tonumber(ts.tv_sec) * 1000 + tonumber(ts.tv_nsec) / 1000000
    end
    return os.clock() * 1000
end

local function status_kb(key)
    local f = io.open("/proc/self/status", "r")
    if not f then return 0 end
    local value = 0
    for line in f:lines() do
        local v = line:match("^" .. key .. ":%s+(%d+)")
        if v then value = tonumber(v); break end
    end
    f:close()
    return value
end
local function mem_snapshot()
    return { rss_kb = status_kb("VmRSS"), hwm_kb = status_kb("VmHWM") }
end

local function parse_args(argv)
    local args = {
        mode = 0,
        width = 600,
        height = 800,
        dpi = 167,
        font_size = 22,
        font_face = "Noto Serif",
        line_spacing = 100,
        margin = 20,
        hyphenation = 1,
        pages = "12,13,14",
        time_all = false,
        cache_dir = "./knuthplass-cache",
        cache_only = false,
        space_shrink = 50,
        space_stretch = 75,
        tracking_shrink = 0,
        tracking_stretch = 0,
        pretolerance = 200,
        tolerance = 2000,
        emergency_stretch = 12,
        last_line_min = 33,
        tracking_delta_max_bp = 0,
        hyphen_penalty = 25,
        explicit_hyphen_penalty = 50,
        line_penalty = 10,
        adjacent_demerits = 10000,
        double_hyphen_demerits = 3000,
        final_hyphen_demerits = 1500,
        all_pages = false,
        layout_stats = nil,
        engine_glyph_expansion = nil,
        hinting_mode = nil,
        hanging_punctuation = nil,
        toggle_hinting = false,
    }
    local i = 1
    while i <= #argv do
        local a = argv[i]
        if a == "--mode" then args.mode = tonumber(argv[i+1]); i = i + 2
        elseif a == "--out" then args.out = argv[i+1]; i = i + 2
        elseif a == "--book" then args.book = argv[i+1]; i = i + 2
        elseif a == "--pages" then args.pages = argv[i+1]; i = i + 2
        elseif a == "--width" then args.width = tonumber(argv[i+1]); i = i + 2
        elseif a == "--height" then args.height = tonumber(argv[i+1]); i = i + 2
        elseif a == "--dpi" then args.dpi = tonumber(argv[i+1]); i = i + 2
        elseif a == "--font-size" then args.font_size = tonumber(argv[i+1]); i = i + 2
        elseif a == "--font-face" then args.font_face = argv[i+1]; i = i + 2
        elseif a == "--line-spacing" then args.line_spacing = tonumber(argv[i+1]); i = i + 2
        elseif a == "--margin" then args.margin = tonumber(argv[i+1]); i = i + 2
        elseif a == "--hyphenation" then args.hyphenation = tonumber(argv[i+1]); i = i + 2
        elseif a == "--cache-dir" then args.cache_dir = argv[i+1]; i = i + 2
        elseif a == "--space-shrink" then args.space_shrink = tonumber(argv[i+1]); i = i + 2
        elseif a == "--space-stretch" then args.space_stretch = tonumber(argv[i+1]); i = i + 2
        elseif a == "--tracking-shrink" then args.tracking_shrink = tonumber(argv[i+1]); i = i + 2
        elseif a == "--tracking-stretch" then args.tracking_stretch = tonumber(argv[i+1]); i = i + 2
        elseif a == "--pretolerance" then args.pretolerance = tonumber(argv[i+1]); i = i + 2
        elseif a == "--tolerance" then args.tolerance = tonumber(argv[i+1]); i = i + 2
        elseif a == "--emergency-stretch" then args.emergency_stretch = tonumber(argv[i+1]); i = i + 2
        elseif a == "--last-line-min" then args.last_line_min = tonumber(argv[i+1]); i = i + 2
        elseif a == "--tracking-delta-max-bp" then args.tracking_delta_max_bp = tonumber(argv[i+1]); i = i + 2
        elseif a == "--hyphen-penalty" then args.hyphen_penalty = tonumber(argv[i+1]); i = i + 2
        elseif a == "--explicit-hyphen-penalty" then args.explicit_hyphen_penalty = tonumber(argv[i+1]); i = i + 2
        elseif a == "--line-penalty" then args.line_penalty = tonumber(argv[i+1]); i = i + 2
        elseif a == "--adjacent-demerits" then args.adjacent_demerits = tonumber(argv[i+1]); i = i + 2
        elseif a == "--double-hyphen-demerits" then args.double_hyphen_demerits = tonumber(argv[i+1]); i = i + 2
        elseif a == "--final-hyphen-demerits" then args.final_hyphen_demerits = tonumber(argv[i+1]); i = i + 2
        elseif a == "--time-all" then args.time_all = true; i = i + 1
        elseif a == "--layout-stats" then args.layout_stats = argv[i+1]; i = i + 2
        elseif a == "--all-pages" then args.all_pages = true; i = i + 1
        elseif a == "--engine-glyph-expansion" then args.engine_glyph_expansion = tonumber(argv[i+1]); i = i + 2
        elseif a == "--hinting-mode" then args.hinting_mode = tonumber(argv[i+1]); i = i + 2
        elseif a == "--hanging-punctuation" then args.hanging_punctuation = tonumber(argv[i+1]); i = i + 2
        elseif a == "--toggle-hinting" then args.toggle_hinting = true; i = i + 1
        elseif a == "--no-png" then args.no_png = true; i = i + 1
        else
            io.stderr:write("Unknown argument: " .. tostring(a) .. "\n")
            os.exit(2)
        end
    end
    if not args.out or not args.book then
        io.stderr:write("Usage: render.lua --book FILE --out DIR [--mode 0|1|2] [--pages 1,2,3] [--time-all]\n")
        os.exit(2)
    end
    return args
end

local args = parse_args(arg)
if args.layout_stats then
    os.remove(args.layout_stats)
    ffi.C.setenv("CR3_KP_STATS_PATH", args.layout_stats, 1)
end
local mode_names = { [0] = "greedy", [1] = "knuth-plass", [2] = "greedy-opt" }
local mode_name = mode_names[args.mode] or ("mode" .. tostring(args.mode))

local function shell_quote(s)
    return "'" .. tostring(s):gsub("'", "'\\''") .. "'"
end

-- Ensure output/cache directories exist.
os.execute("mkdir -p " .. shell_quote(args.out))
os.execute("mkdir -p " .. shell_quote(args.cache_dir))

local t_startup0 = now_ms()

-- Initialise the same engine pieces KOReader uses on first open.
cre.initCache(args.cache_dir, 64 * 1024 * 1024, true, 40)
cre.initHyphDict("./data/hyph/")

-- Register the bundled fonts (same font list the emulator uses).
local finder = io.popen("find -L ./fonts -type f \\( -name '*.ttf' -o -name '*.otf' \\) | sort")
local registered = 0
if finder then
    for path in finder:lines() do
        if path and #path > 0 then
            local ok = pcall(cre.registerFont, path)
            if ok then registered = registered + 1 end
        end
    end
    finder:close()
end
cre.regularizeRegisteredFontsWeights(false)
cre.setAsPreferredFontWithBias(args.font_face, 1 + 128*5 + 256*5)

local doc = cre.newDocView(args.width, args.height, 1) -- page view mode
doc:readDefaults()
doc:setStyleSheet("./data/epub.css", nil)

-- Fixed typography profile, mirroring KOReader defaults for a 6" reader.
doc:setIntProperty("font.hinting.mode", args.hinting_mode or 2)
doc:setIntProperty("font.kerning.mode", 3)
doc:setIntProperty("crengine.doc.embedded.styles.enabled", 1)
doc:setIntProperty("crengine.doc.embedded.fonts.enabled", 1)
doc:setIntProperty("crengine.render.dpi", args.dpi)
doc:setIntProperty("crengine.page.margin.left", args.margin)
doc:setIntProperty("crengine.page.margin.right", args.margin)
doc:setIntProperty("crengine.page.margin.top", args.margin)
doc:setIntProperty("crengine.page.margin.bottom", args.margin)
doc:setIntProperty("crengine.style.space.width.scale.percent", 95)
doc:setIntProperty("crengine.style.space.condensing.percent", 75)
doc:setIntProperty("crengine.style.max.added.letter.spacing.percent", 0)
doc:setIntProperty("crengine.style.cjk.width.scale.percent", 100)
doc:setStringProperty("font.face.default", args.font_face)
doc:setStringProperty("crengine.textlang.main.lang", "en-US")
doc:setStringProperty("crengine.textlang.embedded.langs.enabled", "1")
doc:setStringProperty("crengine.textlang.hyphenation.enabled", tostring(args.hyphenation))
doc:setStringProperty("crengine.textlang.hyphenation.soft.hyphens.only", "0")
doc:setStringProperty("crengine.textlang.hyphenation.force.algorithmic", "0")
doc:setFontSize(args.font_size)
doc:setDefaultInterlineSpace(args.line_spacing)

-- Knuth-Plass / optimal justification configuration (engine defaults).
doc:setIntProperty("crengine.style.line.breaking.mode", args.mode)
if args.engine_glyph_expansion ~= nil then
    doc:setIntProperty("crengine.style.justify.glyph.expansion.enabled", args.engine_glyph_expansion)
    doc:setIntProperty("crengine.style.justify.min.space.floor.percent", 80)
    doc:setIntProperty("crengine.style.justify.min.space.floor.emergency.percent", 70)
end
if args.hanging_punctuation ~= nil then
    doc:setIntProperty("crengine.style.floating.punctuation.enabled", args.hanging_punctuation)
end
local justify = {
    { "crengine.style.justify.space.shrink.percent", args.space_shrink },
    { "crengine.style.justify.space.stretch.percent", args.space_stretch },
    { "crengine.style.justify.tracking.shrink.percent", args.tracking_shrink },
    { "crengine.style.justify.tracking.stretch.percent", args.tracking_stretch },
    { "crengine.style.justify.pretolerance", args.pretolerance },
    { "crengine.style.justify.tolerance", args.tolerance },
    { "crengine.style.justify.hyphen.penalty", args.hyphen_penalty },
    { "crengine.style.justify.explicit.hyphen.penalty", args.explicit_hyphen_penalty },
    { "crengine.style.justify.line.penalty", args.line_penalty },
    { "crengine.style.justify.adjacent.demerits", args.adjacent_demerits },
    { "crengine.style.justify.double.hyphen.demerits", args.double_hyphen_demerits },
    { "crengine.style.justify.final.hyphen.demerits", args.final_hyphen_demerits },
    { "crengine.style.justify.emergency.stretch.percent", args.emergency_stretch },
    { "crengine.style.justify.last.line.min.percent", args.last_line_min },
    { "crengine.style.justify.tracking.delta.max.bp", args.tracking_delta_max_bp },
}
for __, kv in ipairs(justify) do
    doc:setIntProperty(kv[1], kv[2])
end

local t_open0 = now_ms()
local loaded
do
    local ok, r = pcall(function() return doc:loadDocument(args.book) end)
    loaded = ok and r or false
    if not ok then
        io.stderr:write("loadDocument error: " .. tostring(r) .. "\n")
    end
end
local open_ms = now_ms() - t_open0

local t_render0 = now_ms()
doc:renderDocument()
local render_ms = now_ms() - t_render0
local pages = tonumber(doc:getPages()) or 0
local mem_after_render = mem_snapshot()

-- Select pages to rasterise.
local selected = {}
if args.all_pages then
    for p = 1, pages do selected[#selected + 1] = p end
elseif args.pages ~= "" and args.pages ~= "none" then
    for p in tostring(args.pages):gmatch("%d+") do
        selected[#selected + 1] = tonumber(p)
    end
end

local page_results = {}
local buffer = Blitbuffer.new(args.width, args.height)
for __, p in ipairs(selected) do
    if p >= 1 and p <= pages then
        local t_page0 = now_ms()
        ffi.C.setenv("CR3_KP_STATS_PAGE", tostring(p), 1)
        doc:gotoPage(p, false)
        local t_draw0 = now_ms()
        local drawn_images, drawn_surface = doc:drawCurrentPage(buffer, false, false, false, false, false)
        local draw_ms = now_ms() - t_draw0
        local out_path = string.format("%s/%s_p%04d.png", args.out, mode_name, p)
        local png_ms = 0
        if not args.no_png then
            local t_png0 = now_ms()
            buffer:writePNG(out_path)
            png_ms = now_ms() - t_png0
        end
        page_results[#page_results + 1] = {
            page = p,
            draw_ms = draw_ms,
            png_ms = png_ms,
            total_ms = now_ms() - t_page0,
            drawn_images = drawn_images,
            drawn_surface = drawn_surface,
            png = out_path,
        }
    end
end

-- Optional runtime hinting-mode toggle regression: exercises clearCache()
-- invalidation of expanded FT_Face cache pools.
if args.toggle_hinting and pages > 0 then
    local cur = args.hinting_mode or 2
    local nxt = cur == 2 and 0 or 2
    local toggle_page = (selected[1] ~= nil and selected[1] >= 1 and selected[1] <= pages) and selected[1] or 1
    doc:setIntProperty("font.hinting.mode", nxt)
    doc:renderDocument()
    doc:gotoPage(toggle_page, false)
    doc:drawCurrentPage(buffer, false, false, false, false, false)
    if not args.no_png then
        buffer:writePNG(string.format("%s/toggle_hinting_p%04d.png", args.out, toggle_page))
    end
end

-- Optional all-pages draw timing pass (no PNG output).
local all_draw = nil
if args.time_all and pages > 0 then
    local samples = {}
    local sum = 0
    for p = 1, pages do
        ffi.C.setenv("CR3_KP_STATS_PAGE", tostring(p), 1)
        doc:gotoPage(p, false)
        local t0 = now_ms()
        doc:drawCurrentPage(buffer, false, false, false, false, false)
        local dt = now_ms() - t0
        samples[#samples + 1] = dt
        sum = sum + dt
    end
    table.sort(samples)
    local median = samples[math.max(1, math.floor(#samples / 2))]
    local p95 = samples[math.max(1, math.floor(#samples * 0.95))]
    all_draw = {
        pages = #samples,
        total_ms = sum,
        mean_ms = sum / #samples,
        median_ms = median,
        p95_ms = p95,
        max_ms = samples[#samples],
    }
end

local mem_final = mem_snapshot()
local startup_ms = t_open0 - t_startup0

-- Emit a small JSON report without external dependencies.
local function fmt_num(n) return string.format("%.3f", n) end
local function json_escape(s) return tostring(s):gsub("\\", "\\\\"):gsub('"', '\\"') end
local json = {}
table.insert(json, "{")
table.insert(json, string.format('  "mode": %d,', args.mode))
table.insert(json, string.format('  "mode_name": "%s",', json_escape(mode_name)))
table.insert(json, string.format('  "book": "%s",', json_escape(args.book)))
table.insert(json, string.format('  "config": { "width": %d, "height": %d, "dpi": %d, "font_face": "%s", "font_size": %d, "line_spacing": %d, "margin": %d, "hyphenation": %d },',
    args.width, args.height, args.dpi, json_escape(args.font_face), args.font_size, args.line_spacing, args.margin, args.hyphenation))
table.insert(json, string.format('  "registered_fonts": %d,', registered))
table.insert(json, string.format('  "loaded": %s,', loaded and "true" or "false"))
table.insert(json, string.format('  "pages": %d,', pages))
table.insert(json, string.format('  "startup_ms": %s,', fmt_num(startup_ms)))
table.insert(json, string.format('  "open_load_ms": %s,', fmt_num(open_ms)))
table.insert(json, string.format('  "full_render_ms": %s,', fmt_num(render_ms)))
table.insert(json, string.format('  "full_render_ms_per_page": %s,', fmt_num(pages > 0 and render_ms / pages or 0)))
table.insert(json, string.format('  "mem_after_render": { "rss_kb": %d, "hwm_kb": %d },', mem_after_render.rss_kb, mem_after_render.hwm_kb))
table.insert(json, string.format('  "mem_final": { "rss_kb": %d, "hwm_kb": %d },', mem_final.rss_kb, mem_final.hwm_kb))
table.insert(json, '  "rendered_pages": [')
for i, r in ipairs(page_results) do
    local comma = i < #page_results and "," or ""
    table.insert(json, string.format('    { "page": %d, "draw_ms": %s, "png_ms": %s, "total_ms": %s, "drawn_images": %d, "drawn_surface": %s, "png": "%s" }%s',
        r.page, fmt_num(r.draw_ms), fmt_num(r.png_ms), fmt_num(r.total_ms),
        r.drawn_images or 0, fmt_num(r.drawn_surface or 0), json_escape(r.png), comma))
end
table.insert(json, "  ],")
if all_draw then
    table.insert(json, string.format('  "all_pages_draw": { "pages": %d, "total_ms": %s, "mean_ms": %s, "median_ms": %s, "p95_ms": %s, "max_ms": %s }',
        all_draw.pages, fmt_num(all_draw.total_ms), fmt_num(all_draw.mean_ms),
        fmt_num(all_draw.median_ms), fmt_num(all_draw.p95_ms), fmt_num(all_draw.max_ms)))
else
    table.insert(json, '  "all_pages_draw": null')
end
table.insert(json, "}")

local report = table.concat(json, "\n")
local report_path = string.format("%s/metrics_%s.json", args.out, mode_name)
local f = assert(io.open(report_path, "w"))
f:write(report, "\n")
f:close()
print(report)

buffer:free()
doc:close()
