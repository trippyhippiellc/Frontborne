// Frontborne - target dummy and free-for-all deathmatch game mode.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "GameFramework/GameModeBase.h"
#include "FrontborneGameMode.generated.h"

class AFrontborneCharacter;
class AStaticMeshActor;
class UStaticMesh;
class UStaticMeshComponent;
class USceneComponent;

// A simple target with a cube body and a sphere head. Both block Visibility traces.
UCLASS()
class FRONTBORNE_API AFrontborneTargetDummy : public AActor
{
	GENERATED_BODY()

public:
	AFrontborneTargetDummy();

	virtual void Tick(float DeltaSeconds) override;

	void ApplyHit(float Damage, bool bHeadshot, AFrontborneCharacter* Killer);
	void ResetDummy();
	UStaticMeshComponent* GetHeadMesh() const;
	bool IsDead() const { return bDead; }

private:
	UPROPERTY(VisibleAnywhere, Category = "Frontborne")
	TObjectPtr<USceneComponent> Root;

	UPROPERTY(VisibleAnywhere, Category = "Frontborne")
	TObjectPtr<UStaticMeshComponent> BodyMesh;

	UPROPERTY(VisibleAnywhere, Category = "Frontborne")
	TObjectPtr<UStaticMeshComponent> HeadMesh;

	float Health = 100.0f;
	float MaxHealth = 100.0f;
	float RespawnRemaining = 0.0f;
	bool bDead = false;

	static constexpr float RespawnDelay = 2.5f;
};

// Free-for-all deathmatch: kill 2 points, headshot bonus 1, first to ScoreGoal wins.
UCLASS()
class FRONTBORNE_API AFrontborneGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AFrontborneGameMode();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	void OnTargetKilled(AFrontborneCharacter* Killer, bool bHeadshot);
	void OnPlayerDied(AFrontborneCharacter* Victim);
	bool IsMatchOver() const { return bMatchOver; }
	int32 GetScoreGoal() const { return ScoreGoal; }

private:
	AStaticMeshActor* SpawnBox(const FVector& Location, const FVector& Scale);
	void SpawnArena();
	void SpawnDummies();
	void ResetMatch();

	UPROPERTY()
	TObjectPtr<UStaticMesh> CubeMesh;

	UPROPERTY()
	TObjectPtr<UStaticMesh> SphereMesh;

	UPROPERTY()
	TArray<TObjectPtr<AFrontborneTargetDummy>> Dummies;

	int32 ScoreGoal = 30;
	bool bMatchOver = false;
	float MatchEndTime = 0.0f;
	float PlayerRespawnAt = -1.0f;
};
