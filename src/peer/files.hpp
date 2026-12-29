// Filesystem boundary for the libtorrent adapter. A torrent never writes to
// its public name. The worker owns one private directory on the same volume.
#pragma once
#include "abi.h"
#include <windows.h>
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <map>
#include <string>
#include <libtorrent/torrent_info.hpp>
#include <libtorrent/file_storage.hpp>

namespace fs = std::filesystem;
namespace lt = libtorrent;
using std::wstring;

static bool component(wstring const& s) {
    if (s.empty() || s.size() > 240 || s.back() == L'.' || s.back() == L' '
        || s.find_first_of(L"<>:\"/\\|?*") != s.npos) return false;
    for (auto ch : s) {
        if (ch < 32 || ch == 127 || (ch >= 0x202a && ch <= 0x202e)
            || (ch >= 0x2066 && ch <= 0x2069)) return false;
    }
    auto stem = s.substr(0, s.find(L'.'));
    while (!stem.empty() && stem.back() == L' ') stem.pop_back();
    for (auto& ch : stem) if (ch >= L'a' && ch <= L'z') ch -= 32;
    if (stem == L"CON" || stem == L"NUL" || stem == L"PRN" || stem == L"AUX"
        || stem == L"CONIN$" || stem == L"CONOUT$") return false;
    if (stem.size() == 4 && (stem.substr(0,3) == L"COM" || stem.substr(0,3) == L"LPT")
        && wcschr(L"0123456789\u00b9\u00b2\u00b3",stem.back())) return false;
    return true;
}

static bool plain_path(fs::path const& p) {
    DWORD a = GetFileAttributesW(p.c_str());
    if (a == INVALID_FILE_ATTRIBUTES || a & FILE_ATTRIBUTE_REPARSE_POINT) return false;
    return (a & FILE_ATTRIBUTE_DIRECTORY) || fs::hard_link_count(p) == 1;
}

static bool owner_matches(fs::path const& root, wstring const& expected) {
    auto const leaf = root.filename().wstring();
    if (leaf.size() < 13 || leaf.substr(0,9) != L".blooddm-" || leaf.substr(leaf.size()-3) != L".bt"
        || leaf.find_first_not_of(L"0123456789",9) != leaf.size()-3
        || (expected.size() != 40 && expected.size() != 64)) return false;
    auto file = root / L"owner";
    if (!plain_path(root) || !fs::is_directory(root) || !plain_path(file)
        || fs::file_size(file) != expected.size()) return false;
    std::ifstream in(file, std::ios::binary);
    std::string id(expected.size(), '\0');
    return in.read(id.data(), id.size()) && wstring(id.begin(), id.end()) == expected;
}

static bool owned(fs::path const& root, wstring const& expected) {
    if (!owner_matches(root,expected)) return false;
    for (auto const& entry : fs::recursive_directory_iterator(root)) {
        if (!plain_path(entry.path())) return false;
    }
    return true;
}

static bool prepare(fs::path const& stage, wstring const& expected) {
    if (fs::create_directory(stage)) {
        std::ofstream out(stage / L"owner", std::ios::binary | std::ios::trunc);
        for (auto ch : expected) out.put(static_cast<char>(ch));
        out.close();
        if (!out) return false;
    }
    if (!owned(stage, expected)) return false;
    // A crash before the atomic snapshot rename can leave a temporary file.
    auto const tmp = stage / L"source.torrent.tmp";
    if (fs::exists(tmp) && (!fs::is_regular_file(tmp) || !fs::remove(tmp))) return false;
    fs::create_directory(stage / L"data");
    return fs::is_directory(stage / L"data");
}

static void discard(fs::path const& stage, wstring const& expected) {
    if (!owned(stage, expected)) return;
    // Never follow links or remove the destination directory.
    fs::remove_all(stage / L"data");
    fs::remove(stage / L"source.torrent.tmp");
    fs::remove(stage / L"source.torrent");
    fs::remove(stage / L"owner");
    fs::remove(stage);
}

struct CaseLess {
    bool operator()(wstring const& a, wstring const& b) const {
        return CompareStringOrdinal(a.c_str(),-1,b.c_str(),-1,TRUE) == CSTR_LESS_THAN;
    }
};

struct Contents {
    fs::path root;
    std::map<wstring,uint64_t,CaseLess> files;
    uint64_t size = 0;

    bool read(lt::torrent_info const& ti) {
        root.clear();
        files.clear();
        size = 0;
        auto const& layout = ti.layout();
        if (layout.num_files() < 1 || layout.num_files() > 100000) return false;
        for (auto i : layout.file_range()) {
            auto flags = layout.file_flags(i);
            if (flags & lt::file_storage::flag_symlink) return false;
            if (flags & lt::file_storage::flag_pad_file) continue;
            auto p = fs::u8path(layout.file_path(i)).make_preferred();
            if (p.empty() || p.has_root_path()) return false;
            for (auto const& part : p) if (!component(part.wstring())) return false;
            if (root.empty()) root = *p.begin();
            if (root != *p.begin() || layout.file_size(i) < 0) return false;
            auto const n = uint64_t(layout.file_size(i));
            if (!files.emplace(p.native(),n).second) return false;
            size += n;
        }
        return !files.empty() && size > 0;
    }

    // A directory must prefix at least one member. The iterator visits it
    // before its children, so those entries are still in the manifest.
    bool expected_directory(wstring const& path) const {
        auto const prefix = path + L"\\";
        auto const next = files.lower_bound(prefix);
        if (next == files.end() || next->first.size() <= prefix.size()) return false;
        int const n = static_cast<int>(prefix.size());
        return CompareStringOrdinal(prefix.c_str(),n,next->first.c_str(),n,TRUE) == CSTR_EQUAL;
    }

    static void mark_zone(fs::path const& p) {
        std::ofstream zone(fs::path(p.wstring()+L":Zone.Identifier"), std::ios::binary);
        zone << "[ZoneTransfer]\r\nZoneId=3\r\n";
    }

    // Publish consumes this session's manifest after the disk threads exit.
    PeerError publish(fs::path const& stage, fs::path const& dest, wstring const& id) {
        if (!owner_matches(stage,id) || stage.parent_path() != dest.parent_path()
            || !component(dest.filename().wstring())) return Unsafe;
        auto const data = stage / L"data";
        bool const single = files.find(root.native()) != files.end();
        bool found_data = false;
        for (fs::recursive_directory_iterator it(stage), end; it != end; ++it) {
            auto const& p = it->path();
            // Read type, link count and length from the same handle before
            // advancing the iterator into any directory.
            HANDLE h = CreateFileW(p.c_str(),FILE_READ_ATTRIBUTES,
                FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,
                FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS,nullptr);
            if (h == INVALID_HANDLE_VALUE) return IoError;
            BY_HANDLE_FILE_INFORMATION info{};
            bool const ok = GetFileInformationByHandle(h,&info) != FALSE;
            CloseHandle(h);
            if (!ok) return IoError;
            if (info.dwFileAttributes & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DEVICE)) return Unsafe;
            bool const dir = (info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
            if (!dir && info.nNumberOfLinks != 1) return Unsafe;
            if (it.depth() == 0) {
                auto const leaf = p.filename();
                if (dir && leaf == L"data") found_data = true;
                else if (dir || (leaf != L"owner" && leaf != L"source.torrent")) return Unsafe;
                continue;
            }
            auto const relative = p.native().substr(data.native().size()+1);
            if (dir) {
                if (!expected_directory(relative)) return Unsafe;
                continue;
            }
            auto const item = files.find(relative);
            if (item == files.end()) return Unsafe;
            auto const length = (uint64_t(info.nFileSizeHigh) << 32) | info.nFileSizeLow;
            if (length != item->second) return IoError;
            mark_zone(p);
            files.erase(item);
        }
        if (!found_data) return IoError;
        // Libtorrent may omit empty members. Never truncate an existing path.
        for (auto const& item : files) {
            if (item.second != 0) return IoError;
            auto const p = data / item.first;
            fs::create_directories(p.parent_path());
            HANDLE h = CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
            if (h == INVALID_HANDLE_VALUE || !CloseHandle(h)) return IoError;
            mark_zone(p);
        }
        // A magnet's display name may be missing or differ from its real
        // payload. Preserve the actual file extension inside a named folder.
        auto from = data / root;
        if (single && root.extension() != dest.extension()) {
            from = data;
        }
        if (!MoveFileW(from.c_str(), dest.c_str())) return fs::exists(dest) ? Conflict : Storage;
        std::error_code ignored;
        fs::remove(data,ignored);
        fs::remove(stage/L"source.torrent",ignored);
        fs::remove(stage/L"owner",ignored);
        fs::remove(stage,ignored);
        return OK;
    }
};
