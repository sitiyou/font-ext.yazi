--- @since 26.9.1

local M = {}

function M:setup(opts)
	opts = opts or {}
	self.python = opts.python or "python3"
	local args = {}
	local function add(arg) args[#args + 1] = arg end
	if opts.languages then add("--languages=" .. table.concat(opts.languages, ",")) end
	for _, key in ipairs({ "max_languages", "font_size", "background", "foreground" }) do
		if opts[key] ~= nil then add("--" .. key:gsub("_", "-") .. "=" .. opts[key]) end
	end
	if opts.show_font_name == false then add("--hide-name") end
	if opts.show_language == false then add("--hide-language") end
	local keys = {}
	for name in pairs(opts.samples or {}) do keys[#keys + 1] = name end
	table.sort(keys)
	for _, name in ipairs(keys) do add("--sample=" .. name .. "=" .. opts.samples[name]) end
	self.args = args
end

local settings = ya.sync(function(st) return st.python, st.args end)

local function render(job)
	local python, args = settings()
	if not python then return nil, 'Add require("font-ext"):setup {} to init.lua' end
	local base = ya.file_cache(job)
	if not base then return nil, "Yazi cannot cache this font" end
	-- Separate these previews from Yazi's built-in font cache and other settings.
	local cache = Url(tostring(base) .. "-font-ext-" .. ya.hash("v2\0" .. table.concat(args, "\0")))
	if fs.lstat(cache) then return cache end

	local config = os.getenv("YAZI_CONFIG_HOME")
		or ((os.getenv("XDG_CONFIG_HOME") or os.getenv("HOME") .. "/.config") .. "/yazi")
	local output, err = Command(python)
		:arg({ "-I", config .. "/plugins/font-ext.yazi/assets/preview.py", tostring(job.file.path),
			tostring(cache), tostring(job.skip) })
		:arg(args)
		:output()
	if not output then return nil, tostring(err) end
	if not output.status.success then return nil, output.stderr end
	if output.stdout ~= "" then
		-- Scrolling beyond the last face should never create duplicate previews.
		local last = tonumber(output.stdout)
		if not last then return nil, "Invalid font collection index" end
		ya.emit("peek", { last, only_if = job.file.url, scope = job.scope, upper_bound = true })
		return nil
	end
	return cache
end

function M:peek(job)
	local start = ya.time().unix
	local cache, err = render(job)
	if err then
		return ya.preview_widget(job, ui.Text("font-ext: " .. err):area(job.area):wrap(ui.Wrap.YES))
	end
	if not cache then return end
	ya.sleep(math.max(0, rt.preview.image_delay / 1000 + start - ya.time().unix))
	local _, image_err = ya.image_show(cache, job.area)
	ya.preview_widget(job, image_err)
end

function M:seek(job)
	local h = cx.tab.current.hovered
	if h and h.url == job.file.url then
		local step = ya.clamp(-1, job.units, 1)
		ya.emit("peek", { math.max(0, cx.tab.preview.skip + step), only_if = job.file.url, scope = job.scope })
	end
end

function M:preload(job)
	local cache, err = render(job)
	if err then return false, Err("%s", err) end
	return cache ~= nil
end

return M
