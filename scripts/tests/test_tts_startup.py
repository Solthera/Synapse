"""Exercise the application TTS callbacks with deterministic packet interleavings."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


def block(text, marker):
    """Extract one braced C++ block without relying on the next declaration."""
    start = text.index(marker)
    depth = 0
    for i in range(text.index('{', start), len(text)):
        if text[i] == '{':
            depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise ValueError(f'Unclosed block: {marker}')


class TtsStartupTest(unittest.TestCase):
    def test_startup_order_and_cancellation(self):
        cc = (ROOT / 'main/application.cc').read_text(encoding='utf8')
        header = (ROOT / 'main/application.h').read_text(encoding='utf8')
        code = r"""
#include <cstdint>
#include <mutex>
#include <atomic>
#include <optional>
constexpr int64_t kMusicRequestTimeoutUs = 30000000;
constexpr int64_t kMusicProgressTimeoutUs = 15000000;
static int64_t now_us = 0;
int64_t esp_timer_get_time(){return now_us;}
constexpr int MAIN_EVENT_STATE_CHANGED = 1;
void xEventGroupSetBits(int& bits, int mask){bits |= mask;}
#include <cstring>
#include <string>
#include <memory>
#include <functional>
#include <vector>
#include <deque>
#include <cassert>
#include <cstdio>
#define ESP_LOGI(...) ((void)0)
int warnings=0;
#define ESP_LOGW(...) (++warnings)
#define MAX_DECODE_PACKETS_IN_QUEUE 20
struct AudioStreamPacket { int id; };
using Packet=std::unique_ptr<AudioStreamPacket>;
struct cJSON { const char* valuestring; };
bool cJSON_IsString(const cJSON* s){return s && s->valuestring;}
const cJSON* cJSON_GetObjectItem(const cJSON* s, const char* k){
    static const cJSON type{"tts"};
    return strcmp(k,"type")==0 ? &type : s;
}
namespace Lang::Sounds { constexpr int OGG_POPUP=0; }
enum class PowerSaveLevel { LOW_POWER };
struct Board {
    static Board& GetInstance(){static Board board; return board;}
    Board* GetDisplay(){return this;}
    void SetChatMessage(const char*,const char*){}
    void SetPowerSaveLevel(PowerSaveLevel){}
};
struct Protocol {
    int listen_requests=0;
    void SendStartListening(int){++listen_requests;}
    std::function<void(Packet)> audio;
    void OnIncomingAudio(std::function<void(Packet)> fn){audio=fn;}
    std::function<void()> closed;
    void OnAudioChannelClosed(std::function<void()> fn){closed=fn;}
    bool open=false;
    int closes=0;
    bool IsAudioChannelOpened(){return open;}
    void CloseAudioChannel(){open=false; ++closes; if(closed) closed();}
    void send(int n){audio(std::make_unique<AudioStreamPacket>(AudioStreamPacket{n}));}
} proto;
enum { kDeviceStateListening, kDeviceStateSpeaking, kDeviceStateIdle, kDeviceStateNotifying, kDeviceStateConnecting };
enum { kListeningModeAutoStop, kListeningModeManualStop, kListeningModeRealtime };
struct Application {
    std::shared_ptr<Protocol> protocol_{&proto, [](Protocol*){}};
    bool pending_listening_start_=false, play_popup_on_listening_=false;
    void StartListeningAudio();
    void ConfigureWakeWordForListening(){}
    int event_group_ = 0;
    @music_members
    uint32_t notification_playback_id_=0;
    bool HasLocalMusic() const {return MusicPending() || music_playback_id_;}
    std::string PlayLocalMusic(const char*, bool);
    std::string StopLocalMusic();
    std::string LocalMusicStatus() const;
    void HandleNotificationFinished(uint32_t, bool);
    struct Player {
        bool busy=false, output=false, worker_running=false;
        uint32_t id=0;
        void Stop(){busy=false;}
        bool IsBusy(uint32_t query=0) const {
            return (busy || worker_running) && (!query || query==id);
        }
        std::optional<uint32_t> OutputPosition(uint32_t query) const {
            if (query==id && output) return 0;
            return std::nullopt;
        }
    } notify_player_;
    uint32_t StartNotification(const char*, std::initializer_list<int>){
        assert(device_state_==kDeviceStateIdle && !proto.open);
        assert(audio_service_.IsPlaybackIdle() && audio_service_.IsPlaybackOutputDrained());
        notify_player_={true,false,false,++notification_playback_id_};
        device_state_=kDeviceStateNotifying;
        return notification_playback_id_;
    }
    void StopNotification(const char* music_result="idle: stopped");
    void ResetProtocol();
    void listening_event(){ if(MusicHoldsListening()) return; @listening }
    void playback_drained(){ @drained }
    int device_state_=kDeviceStateListening, listening_mode_=0;
    std::deque<std::function<void()>> jobs;
    struct Sink {
        std::vector<int> frames;
        bool mic=true, wake=false;
        std::string events;
        void PlaySound(int){}
        bool IsAudioProcessorRunning(){return mic;}
        bool dma_drained=true;
        bool IsPlaybackOutputDrained(){return dma_drained;}
        bool IsPlaybackIdle(){return frames.empty();}
        bool IsAfeWakeWord(){return true;}
        void EnableVoiceProcessing(bool value){mic=value; events+="mic ";}
        void EnableWakeWordDetection(bool value){wake=value; events+="wake ";}
        void ResetDecoder(){events+="reset ";frames.clear();proto.send(3);}
        void PushPacketToDecodeQueue(Packet p){
            events+="frame ";
            if(frames.size()<MAX_DECODE_PACKETS_IN_QUEUE) frames.push_back(p->id);
        }
    } audio_service_;
    void Schedule(std::function<void()> fn){jobs.push_back(fn);}
    void drain(){while(!jobs.empty()){auto f=jobs.front(); jobs.pop_front(); f();}}
    bool aborted_=false;
    int GetDeviceState(){return device_state_;}
    bool SetDeviceState(int s){
        device_state_=s;
        if(s==kDeviceStateSpeaking){
            proto.send(2); // after state publication, before decoder reset
        }
        return true;
    }
    @members
    void setup(){ @audio }
    void install_close_callback(){ @close }
    void json(const char* state_value){
        cJSON message{state_value};
        auto root=&message;
        auto type=cJSON_GetObjectItem(root,"type");
        @json
    }
};
@cancel
@reset
@listen_start
@music_methods
int main(){
    Application a;
    a.setup();
    proto.send(99);
    assert(a.pending_tts_packets_.capacity()==0);
    auto& q=a.audio_service_.frames;
    a.json("start"); proto.send(1); a.drain();
    @state_event
    proto.send(4);
    assert((q==std::vector<int>{1,2,3,4}));
    a.json("stop"); a.drain(); proto.send(5); assert(q.size()==4);
    a.json(nullptr); a.drain();
    a.json("start"); proto.send(8); a.CancelTts(); a.drain();
    assert(a.device_state_==kDeviceStateListening && q.size()==4);
    a.json("start"); proto.send(9); a.json("start"); proto.send(1); a.drain();
    assert((q==std::vector<int>{1,2,3}));
    a.CancelTts(); proto.send(6); assert(q.size()==3);
    a.json("stop"); a.drain();
    assert(a.device_state_==kDeviceStateListening);
    auto& sink=a.audio_service_;
    sink.mic=true; sink.wake=false; sink.events.clear();
    a.json("start"); proto.send(7); a.json("stop"); a.drain();
    assert((q==std::vector<int>{7,2,3}));
    assert(a.device_state_==kDeviceStateListening);
    assert(sink.events=="mic wake reset frame frame frame ");
    assert(!sink.mic && sink.wake);
    a.listening_event();
    assert(a.pending_listening_start_ && !sink.mic);
    q.clear(); a.playback_drained(); a.playback_drained();
    assert(sink.mic && proto.listen_requests==1 && !a.pending_listening_start_);
    a.json("start"); proto.send(8); a.json("stop"); a.drain();
    a.listening_event();
    assert(a.pending_listening_start_ && !sink.mic);
    // Without a close callback the deferred drain must not restart capture.
    a.ResetProtocol(); a.drain();
    q.clear(); a.playback_drained();
    assert(!sink.mic && !a.pending_listening_start_ && proto.listen_requests==1);
    assert(!a.protocol_ && a.device_state_==kDeviceStateIdle);
    a.protocol_={&proto, [](Protocol*){}};
    a.json("start");
    for(int i=0;i<8;i++) proto.send(i);
    assert(warnings==0 && a.pending_tts_packets_.size()==8);
    for(int i=8;i<70;i++) proto.send(i);
    assert(warnings==1 && a.pending_tts_packets_.size()==8);
    a.drain();
    assert(!a.tts_overflow_logged_ && a.pending_tts_packets_.capacity()==0);
    assert(q.size()==8);
    for(int i=0;i<8;++i) assert(q[i]==i);
    a.json("start");
    for(int i=0;i<9;i++) proto.send(i);
    assert(warnings==2 && a.tts_overflow_logged_);
    a.CancelTts();
    assert(!a.tts_overflow_logged_ && a.pending_tts_packets_.capacity()==0);
    a.json("stop"); a.CancelTts(); a.drain();
    assert(a.device_state_==kDeviceStateListening);
    a.json("start"); proto.send(11); a.json("stop");
    a.json("start"); proto.send(12); a.drain();
    assert((q==std::vector<int>{12,2,3}));
    assert(a.device_state_==kDeviceStateSpeaking);
    // The first start has already run. Its queued stop is superseded.
    q.resize(MAX_DECODE_PACKETS_IN_QUEUE, 99);
    a.aborted_=true;
    a.json("stop"); a.json("start"); proto.send(13); a.drain();
    assert((q==std::vector<int>{13,3}));
    assert(!a.aborted_ && a.device_state_==kDeviceStateSpeaking);
    a.listening_mode_=kListeningModeManualStop;
    a.json("stop"); a.drain();
    assert(a.device_state_==kDeviceStateIdle);
    a.listening_mode_=kListeningModeRealtime;
    sink.mic=true; sink.wake=false; sink.events.clear();
    a.json("start"); proto.send(14); a.drain();
    assert(sink.mic && !sink.wake && sink.events=="reset frame frame frame ");
    a.ResetProtocol(); a.json("start"); proto.send(15); a.drain();
    assert(!a.protocol_ && a.pending_tts_packets_.empty());
    assert((q==std::vector<int>{14,2,3}));
    assert(a.device_state_==kDeviceStateIdle);
    a.protocol_={&proto, [](Protocol*){}};
    a.json("start"); a.drain();
    a.ResetProtocol(); a.json("stop"); a.drain();
    assert(!a.protocol_ && a.device_state_==kDeviceStateIdle);
    // A tool can be called mid-utterance. Its pre-existing TTS stop must not
    // close the channel before the post-tool reply starts.
    a.protocol_={&proto, [](Protocol*){}};
    a.network_available_=true;
    a.listening_mode_=kListeningModeAutoStop;
    proto.open=true;
    a.install_close_callback();
    a.json("start"); a.drain();
    constexpr auto track="local-track";
    assert(a.PlayLocalMusic(track,true).find("pending")==0);
    a.json("stop"); a.drain();
    a.AdvanceLocalMusic();
    assert(proto.open);
    a.json("start"); proto.send(1); a.drain();
    assert(a.PlayLocalMusic(track,true).find("pending")==0);
    a.json("stop"); a.drain();
    a.listening_event();
    a.AdvanceLocalMusic();
    assert(proto.open && !sink.mic);
    q.clear(); sink.dma_drained=false;
    a.AdvanceLocalMusic(); assert(proto.open);
    sink.dma_drained=true;
    const int previous_closes=proto.closes;
    a.AdvanceLocalMusic(); assert(!proto.open && proto.closes==previous_closes+1);
    a.json("start"); proto.send(99); a.drain();
    assert(q.empty());
    assert(a.LocalMusicStatus()=="starting");
    auto first_id=a.music_playback_id_;
    a.notify_player_.output=true;
    assert(a.PlayLocalMusic(track,true)=="active");
    a.HandleNotificationFinished(first_id,true);
    assert(a.LocalMusicStatus()=="idle: completed");
    a.PlayLocalMusic(track,false); a.AdvanceLocalMusic();
    a.HandleNotificationFinished(first_id,false);
    assert(a.LocalMusicStatus()=="starting"); // stale EOF
    a.HandleNotificationFinished(a.music_playback_id_,false);
    assert(a.LocalMusicStatus().find("failed")==0);
    a.PlayLocalMusic(track,false); a.AdvanceLocalMusic();
    a.notify_player_.worker_running=true;
    assert(a.StopLocalMusic().find("stopping")==0);
    assert(a.device_state_==kDeviceStateIdle);
    assert(a.PlayLocalMusic(track,false).find("busy")==0);
    a.notify_player_.worker_running=false;
    assert(a.LocalMusicStatus()=="idle: stopped");
    ++a.notify_player_.id;
    a.notify_player_.busy=true; // unrelated notification
    assert(a.PlayLocalMusic(track,false).find("busy")==0);
    a.StopLocalMusic(); assert(a.notify_player_.busy);
    a.notify_player_.busy=false;
    proto.open=true;
    a.music_closed_channel_=false;
    a.device_state_=kDeviceStateListening;
    a.PlayLocalMusic(track,true); a.StopLocalMusic();
    a.json("start"); a.drain(); a.json("stop"); a.drain();
    assert(!a.HasLocalMusic() && proto.open);
    a.PlayLocalMusic(track,true);
    now_us+=31000000;
    a.AdvanceLocalMusic();
    assert(!a.HasLocalMusic() && a.LocalMusicStatus().find("failed")==0 && proto.open);

    // Manual-stop TTS returns to Idle while the audio channel remains open.
    a.listening_mode_=kListeningModeManualStop;
    a.PlayLocalMusic(track,true);
    a.json("start"); proto.send(9); a.drain(); a.json("stop"); a.drain();
    assert(a.device_state_==kDeviceStateIdle && proto.open);
    q.clear(); a.AdvanceLocalMusic(); a.drain();
    assert(!proto.open && a.LocalMusicStatus()=="starting");
    now_us+=16000000; a.AdvanceLocalMusic();
    assert(a.LocalMusicStatus()=="failed: no playback progress");

}
"""
        # In the original implementation the later state event cleared frames
        # queued after Speaking was published. Simulate that event separately.
        handler = block(cc, 'void Application::HandleStateChangedEvent')
        speaking = handler.split('case kDeviceStateSpeaking:')[1].split('break;')[0]
        code = code.replace('@state_event', 'a.audio_service_.ResetDecoder();'
                            if 'audio_service_.ResetDecoder();' in speaking else '')
        code = code.replace('@listening', block(handler, 'if (play_popup_on_listening_ ||'))
        code = code.replace('@drained', block(cc, 'if (pending_listening_start_ &&'))
        code = code.replace('@members', '\n'.join(
            line for line in header.splitlines()
            if 'tts_' in line or any(name in line for name in (
                'kTtsStartupFrames', 'BeginTts()', 'ClearTtsBufferLocked()', 'CancelTts()'))))
        code = code.replace('@music_members', header[header.index('    enum class MusicWait'):
                                                     header.index('    std::unique_ptr<Ota>')])
        music = cc[cc.index('std::string Application::PlayLocalMusic'):
                   cc.index('uint32_t Application::StartNotification')]
        code = code.replace('@music_methods', music + block(cc, 'void Application::StopNotification(') +
                            block(cc, 'void Application::HandleNotificationFinished'))
        code = code.replace('@close', block(cc, 'protocol_->OnAudioChannelClosed(') + ');')
        code = code.replace('@audio', block(cc, 'protocol_->OnIncomingAudio(') + ');')
        tts = block(cc, 'if (strcmp(type->valuestring, "tts")')
        start = 'if (strcmp(state->valuestring, "start")'
        stop = 'if (strcmp(state->valuestring, "stop")'
        code = code.replace('@json', tts[tts.index('{') + 1:tts.index(start)] +
                            block(tts, start) + ' else ' + block(tts, stop))
        code = code.replace('@cancel', '\n'.join(block(cc, marker) for marker in (
            'uint32_t Application::BeginTts()', 'void Application::ClearTtsBufferLocked()',
            'void Application::CancelTts()')))
        code = code.replace('@reset', block(cc, 'void Application::ResetProtocol()'))
        code = code.replace('@listen_start', block(cc, 'void Application::StartListeningAudio()'))
        self.compile_and_run(code)

    def compile_and_run(self, code):
        if not shutil.which('c++') and not importlib.util.find_spec('ziglang'):
            self.skipTest('requires c++ or ziglang')
        compiler = [shutil.which('c++')] if shutil.which('c++') else [sys.executable, '-m', 'ziglang', 'c++']
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory) / 'test.cc'
            exe = src.with_suffix('.exe')
            src.write_text(code, encoding='utf8')
            subprocess.run([*compiler, '-std=c++17', str(src), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)


if __name__ == '__main__':
    unittest.main()
