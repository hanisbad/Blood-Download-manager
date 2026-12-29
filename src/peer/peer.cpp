// Thin Windows binding to libtorrent. No application state or file paths cross
// threads. The Blood worker owns this handle until Stop or Publish.
#include "files.hpp"
#include <libtorrent/add_torrent_params.hpp>
#include <libtorrent/disabled_disk_io.hpp>
#include <libtorrent/load_torrent.hpp>
#include <libtorrent/magnet_uri.hpp>
#include <libtorrent/session.hpp>
#include <libtorrent/session_params.hpp>
#include <libtorrent/settings_pack.hpp>
#include <libtorrent/torrent_flags.hpp>
#include <libtorrent/torrent_status.hpp>
#include <memory>
#include <limits>
#include <utility>
#include <vector>

namespace {
using sp = lt::settings_pack;
namespace tf = lt::torrent_flags;
using Params = lt::add_torrent_params;

wstring identifier(lt::info_hash_t const& h) {
    if (!h.has_v1() && !h.has_v2()) return {};
    auto p = h.has_v2() ? h.v2.data() : h.v1.data();
    wstring result;
    for (int i=0; i<(h.has_v2()?32:20); ++i) {
        unsigned char b = static_cast<unsigned char>(p[i]);
        result += L"0123456789abcdef"[b >> 4];
        result += L"0123456789abcdef"[b & 15];
    }
    return result;
}

bool local_test() {
    wchar_t flag[2]{};
    return GetEnvironmentVariableW(L"BLOOD_DM_HOME",nullptr,0) > 1
        && GetEnvironmentVariableW(L"BLOOD_DM_PEER_LOCAL",flag,2) == 1 && flag[0] == L'1';
}

int rate(uint64_t cap) {
    return static_cast<int>(std::min<uint64_t>(cap,INT_MAX));
}

// BEP 9 accepts both literal and URI-escaped separators in x.pe links.
// libtorrent 2.1.3 accepts literal IP:port. Decode just the address punctuation,
// without treating data in other fields as separators or starting a new key.
std::string magnet_text(wstring const& value) {
    auto uri = fs::path(value).u8string();
    uri.replace(0,8,"magnet:?");
    for (auto pos = uri.find_first_of("?&"); pos != uri.npos; pos=uri.find('&',pos+1)) {
        if (uri.compare(pos+1,5,"x.pe=") != 0) continue;
        for (auto i = pos+6; i+2<uri.size() && uri[i]!='&'; ++i) {
            if (uri[i] != '%') continue;
            char sep = '\0';
            auto key = uri.substr(i,3);
            if (key=="%3A" || key=="%3a") sep=':';
            if (key=="%5B" || key=="%5b") sep='[';
            if (key=="%5D" || key=="%5d") sep=']';
            if (sep) uri.replace(i,3,1,sep);
        }
    }
    return uri;
}

// The old snapshot remains usable until the replacement is completely written.
bool save_snapshot(fs::path const& snapshot, std::vector<char> const& bytes) {
    auto const tmp = snapshot.parent_path() / L"source.torrent.tmp";
    HANDLE file = CreateFileW(tmp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if (file == INVALID_HANDLE_VALUE) return false;
    DWORD written = 0;
    auto const length = static_cast<DWORD>(bytes.size()); // bounded to 16 MiB
    bool const saved = WriteFile(file,bytes.data(),length,&written,nullptr)
        && written == length && FlushFileBuffers(file);
    bool const closed = CloseHandle(file) != FALSE;
    if (saved && closed && MoveFileExW(tmp.c_str(),snapshot.c_str(),
            MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) return true;
    DeleteFileW(tmp.c_str());
    return false;
}

struct Source {
    Params args;
    Contents contents;
    wstring title, id;
    bool magnet = false;

    PeerError read_file(fs::path const& p, wstring const& expected, std::vector<char>& bytes) {
        if (!plain_path(p) || !fs::is_regular_file(p)) return Invalid;
        auto const n = fs::file_size(p);
        if (!n || n > 16*1024*1024) return Invalid;
        bytes.resize(static_cast<size_t>(n));
        std::ifstream src(p,std::ios::binary);
        if (!src.read(bytes.data(),static_cast<std::streamsize>(n))) return Invalid;
        lt::error_code ec;
        auto parsed = lt::load_torrent_buffer({bytes.data(),static_cast<ptrdiff_t>(n)},ec,{});
        if (ec || !parsed.ti) return Invalid;
        auto const hash = identifier(parsed.ti->info_hashes());
        if (hash.empty()) return Invalid;
        if (!expected.empty() && hash != expected) return Changed;
        if (!contents.read(*parsed.ti)) return Unsafe;
        args = std::move(parsed);
        id = hash;
        title = contents.root.wstring();
        return OK;
    }

    PeerError load(wstring const& input, fs::path const& stage, wstring const& expected) {
        if (input.empty() || input.size() >= 32768) return Invalid;
        magnet = _wcsnicmp(input.c_str(),L"magnet:?",8)==0;
        lt::error_code ec;
        if (magnet) {
            args = lt::parse_magnet_uri(magnet_text(input),ec);
            // The publisher requires the full manifest.
            if (ec || (args.flags & tf::default_dont_download)) return Invalid;
            id = identifier(args.info_hashes);
            title = fs::u8path(args.name).wstring();
            if (!component(title)) title = L"Torrent-" + id.substr(0,12);
        } else {
            auto const p = fs::path(input);
            auto const snapshot = stage / L"source.torrent";
            if (_wcsicmp(p.extension().c_str(),L".torrent") != 0 || !p.is_absolute()) return Invalid;
            std::vector<char> bytes;
            auto const cached = stage.empty() ? Invalid : read_file(snapshot,expected,bytes);
            if (cached == Unsafe) return Unsafe;
            if (cached != OK) {
                auto const result = read_file(p,expected,bytes);
                if (result == Invalid && cached == Changed) return Changed;
                if (result != OK) return result;
                if (!stage.empty() && !save_snapshot(snapshot,bytes)) return Storage;
            }
        }
        if (id.empty()) return Invalid;
        if (!expected.empty() && id != expected) return Changed;
        // No executable file associations, embedded HTTP seeds or user
        // redirects. Only the BitTorrent protocol and its trackers are used.
        args.url_seeds.clear();
        args.dht_nodes.clear();
        args.renamed_files.clear();
        args.file_priorities.clear();
        args.piece_priorities.clear();
        args.flags &= ~(tf::paused | tf::auto_managed | tf::seed_mode | tf::upload_mode);
        return OK;
    }
};

struct Session {
    fs::path stage, dest;
    Source source;
    std::unique_ptr<lt::session> session;
    lt::torrent_handle handle;
    bool discovery = false, complete = false;
    uint64_t cap = 0;
    unsigned payload_polls = 0;

    PeerError start(PeerState& io) {
        bool const local = local_test();
        discovery = !source.args.ti;
        // Only the discovery pass needs the original parameters again.
        auto args = discovery ? source.args : std::move(source.args);
        // Metadata-only magnets initially use a no-storage backend. The real
        // destination is untouched until each member path has been checked.
        if (discovery) args.flags |= tf::upload_mode;
        args.save_path = (stage / L"data").u8string();
        args.download_limit = rate(io.limit);
        cap = io.limit;
        sp s;
        s.set_bool(sp::enable_dht,!local && (!args.ti || !args.ti->priv()));
        s.set_bool(sp::enable_upnp,false);
        s.set_bool(sp::enable_natpmp,false);
        s.set_bool(sp::enable_lsd,false);
        s.set_bool(sp::ssrf_mitigation,true);
        s.set_bool(sp::no_connect_privileged_ports,true);
        s.set_int(sp::stop_tracker_timeout,1);
        s.set_int(sp::connections_limit,80);
        s.set_int(sp::alert_queue_size,256);
        s.set_str(sp::listen_interfaces,local ? "127.0.0.1:0" : "0.0.0.0:0,[::]:0");
        if (local) {
            s.set_str(sp::outgoing_interfaces,"127.0.0.1");
            s.set_str(sp::dht_bootstrap_nodes,"");
            s.set_bool(sp::enable_incoming_utp,false);
            s.set_bool(sp::enable_outgoing_utp,false);
            s.set_bool(sp::allow_multiple_connections_per_ip,true);
            for (auto const& url : args.trackers)
                if (url.rfind("http://127.0.0.1:",0) != 0 || url.find('@') != url.npos) return Unsafe;
            for (auto const& endpoint : args.peers)
                if (!endpoint.address().is_loopback()) return Unsafe;
        }
        lt::session_params settings(std::move(s));
        if (discovery) settings.disk_io_constructor = lt::disabled_disk_io_constructor;
        if (local) {
            using a4 = lt::address_v4;
            using a6 = lt::address_v6;
            auto& filter = settings.ip_filter;
            filter.add_rule(a4(),a4(0xffffffff),lt::ip_filter::blocked);
            filter.add_rule(a4::loopback(),a4::loopback(),0);
            filter.add_rule(a6(),lt::make_address("ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff"),lt::ip_filter::blocked);
        }
        session = std::make_unique<lt::session>(std::move(settings));
        lt::error_code ec;
        handle = session->add_torrent(std::move(args),ec);
        if (ec || !handle.is_valid()) return Network;
        io.phase = discovery ? 1 : 2;
        io.total = source.contents.size;
        return OK;
    }

    PeerError poll(PeerState& io) {
        if (cap != io.limit) {
            handle.set_download_limit(rate(io.limit));
            cap = io.limit;
        }
        // Include partial blocks near the UI refresh cadence. Every poll still
        // observes errors, completion and rate changes.
        bool const accurate = !discovery && payload_polls++ % 3 == 0;
        auto const st = handle.status(accurate ? lt::torrent_handle::query_accurate_download_counters
                                               : lt::status_flags_t{});
        if (st.errc) return IoError;
        io.peers = std::max(st.num_peers,0);
        io.upload = std::max(st.upload_payload_rate,0);
        if (discovery) {
            if (!st.has_metadata) return OK;
            auto ti = handle.torrent_file();
            if (!ti || !source.contents.read(*ti)) return Unsafe;
            // libtorrent verifies the magnet's info hashes. Keep those of
            // the resolved metadata when a hybrid torrent adds a second hash.
            source.args.ti = std::move(ti);
            source.args.info_hashes = source.args.ti->info_hashes();
            session.reset();
            return start(io);
        }
        // Some write failures enter upload mode without setting errc.
        if (st.flags & tf::upload_mode) return IoError;
        auto const checking = st.state == lt::torrent_status::checking_files
            || st.state == lt::torrent_status::checking_resume_data;
        // A lightweight sample excludes unfinished pieces. Keep the last
        // accurate value between samples so progress doesn't oscillate.
        if (accurate || checking || io.phase == 2)
            io.done = std::min(io.total,uint64_t(std::max<int64_t>(0,st.total_wanted_done)));
        io.phase = checking ? 2 : 3;
        if (st.is_seeding && !checking) {
            complete = true;
            io.phase = 4;
            io.done = io.total;
        }
        return OK;
    }
};
} // namespace

extern "C" __declspec(dllexport) uint32_t blood_peer_v1(PEER_ARGS) noexcept {
    try {
        if (!io) return Invalid;
        if (operation == Inspect) {
            Source s;
            auto result = s.load(source,{},L"");
            if (result != OK) return result;
            if (s.title.size() >= 260 || s.id.size() >= 100) return Invalid;
            wcscpy_s(name,260,s.title.c_str());
            wcscpy_s(id,100,s.id.c_str());
            io->total = s.contents.size;
            return OK;
        }
        if (operation == Discard) {
            discard(stage,expected);
            return OK;
        }
        if (operation == Begin) {
            if (io->instance || !*expected) return Invalid;
            auto task = std::make_unique<Session>();
            task->stage = fs::path(stage);
            task->dest = fs::path(dest);
            if (task->stage.parent_path() != task->dest.parent_path()
                || !component(task->dest.filename().wstring())) return Unsafe;
            if (fs::exists(task->dest)) return Conflict;
            if (!prepare(task->stage,expected)) return Storage;
            auto result = task->source.load(source,task->stage,expected);
            if (result != OK) return result;
            result = task->start(*io);
            if (result != OK) return result;
            io->instance = reinterpret_cast<uintptr_t>(task.release());
            return OK;
        }
        if (!io->instance) return Invalid;
        auto raw = reinterpret_cast<Session*>(io->instance);
        if (operation == Poll) return raw->poll(*io);
        std::unique_ptr<Session> task(raw);
        io->instance = 0;
        // The session destructor joins peer and disk threads and flushes
        // queued writes before any rename or removal becomes possible.
        task->session.reset();
        if (operation == Stop) return OK;
        if (operation != Publish || !task->complete) return Invalid;
        return task->source.contents.publish(task->stage,task->dest,task->source.id);
    } catch (fs::filesystem_error const&) {
        return Storage;
    } catch (...) {
        return operation == Inspect ? Invalid : Network;
    }
}
