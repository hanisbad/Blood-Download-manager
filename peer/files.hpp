// Filesystem boundary for the libtorrent adapter. A torrent never writes to
// its public name. The worker owns one private directory on the same volume.
#pragma once
#include "abi.h"
#include <windows.h>
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <set>
#include <string>
#include <vector>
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

static bool clean_tree(fs::path const& root) {
    if (!plain_path(root) || !fs::is_directory(root)) return false;
    for (auto const& entry : fs::recursive_directory_iterator(root)) {
        if (!plain_path(entry.path())) return false;
    }
    return true;
}

static bool owned(fs::path const& root, wstring const& expected) {
    auto const leaf = root.filename().wstring();
    if (leaf.size() < 13 || leaf.substr(0,9) != L".blooddm-" || leaf.substr(leaf.size()-3) != L".bt"
        || leaf.find_first_not_of(L"0123456789",9) != leaf.size()-3
        || (expected.size() != 40 && expected.size() != 64)) return false;
    auto file = root / L"owner";
    if (!plain_path(root) || !plain_path(file) || fs::file_size(file) != expected.size()) return false;
    std::ifstream in(file, std::ios::binary);
    std::string id(expected.size(), '\0');
    return in.read(id.data(), id.size()) && wstring(id.begin(), id.end()) == expected && clean_tree(root);
}

static bool prepare(fs::path const& stage, wstring const& expected) {
    if (fs::create_directory(stage)) {
        std::ofstream out(stage / L"owner", std::ios::binary | std::ios::trunc);
        for (auto ch : expected) out.put(static_cast<char>(ch));
        out.close();
        if (!out) return false;
    }
    if (!owned(stage, expected)) return false;
    fs::create_directory(stage / L"data");
    return fs::is_directory(stage / L"data");
}

static void discard(fs::path const& stage, wstring const& expected) {
    if (!owned(stage, expected)) return;
    // Never follow links or remove the destination directory.
    fs::remove_all(stage / L"data");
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
    std::vector<std::pair<fs::path,uint64_t>> files;
    uint64_t size = 0;

    bool read(lt::torrent_info const& ti) {
        auto const& layout = ti.layout();
        if (layout.num_files() < 1 || layout.num_files() > 100000) return false;
        std::set<wstring,CaseLess> unique;
        for (auto i : layout.file_range()) {
            auto flags = layout.file_flags(i);
            if (flags & lt::file_storage::flag_symlink) return false;
            if (flags & lt::file_storage::flag_pad_file) continue;
            auto p = fs::u8path(layout.file_path(i)).make_preferred();
            if (p.empty() || p.has_root_path() || !unique.insert(p.wstring()).second) return false;
            for (auto const& part : p) if (!component(part.wstring())) return false;
            if (root.empty()) root = *p.begin();
            if (root != *p.begin() || layout.file_size(i) < 0) return false;
            auto const n = uint64_t(layout.file_size(i));
            size += n;
            files.emplace_back(std::move(p),n);
        }
        return !files.empty() && size > 0;
    }

    PeerError publish(fs::path const& stage, fs::path const& dest, wstring const& id) const {
        if (!owned(stage,id) || stage.parent_path() != dest.parent_path()
            || !component(dest.filename().wstring())) return Unsafe;
        auto const data = stage / L"data";
        // The session has shut down and closed its handles. Verify every final
        // length, including zero-length members, before the single rename.
        for (auto const& item : files) {
            auto const p = data / item.first;
            if (!fs::exists(p) && !item.second) {
                fs::create_directories(p.parent_path());
                std::ofstream empty(p, std::ios::binary);
            }
            if (!plain_path(p) || !fs::is_regular_file(p) || fs::file_size(p) != item.second)
                return IoError;
            // Like HTTP downloads, keep Windows' Internet-zone marker on NTFS.
            std::ofstream zone(fs::path(p.wstring()+L":Zone.Identifier"), std::ios::binary);
            zone << "[ZoneTransfer]\r\nZoneId=3\r\n";
        }
        // A magnet's display name may be missing or differ from its real
        // payload. Preserve the actual file extension inside a named folder.
        auto from = data / root;
        if (root.extension() != dest.extension() && fs::is_regular_file(from)) {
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
